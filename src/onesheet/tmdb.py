"""Search TMDB and fetch title details."""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from typing import Any, Protocol, cast

import httpx

from onesheet.dates import year_from_date
from onesheet.titles import Candidate, Title, TitleKind

BASE_URL = "https://api.themoviedb.org/3"
IMAGE_BASE_URL = "https://image.tmdb.org/t/p"
SEARCH_LANGUAGES = ("en-CA", "fr-CA")
REQUEST_TIMEOUT_SECONDS = 10.0
MAX_RETRY_WAIT_SECONDS = 10.0
ADULT_FILTER = "false"
FIRST_PAGE = 1
THEATRICAL_RELEASE_TYPE = 3
RATING_COUNTRIES = ("CA", "US")
TOO_MANY_REQUESTS = 429
UNREADABLE_RESPONSE = "TMDB sent an unreadable response"


class CatalogError(Exception):
    """A catalog request failed or returned something unreadable."""


class Catalog(Protocol):
    """What matching needs from a title catalog."""

    def search(self, name: str, kind: TitleKind | None) -> list[Candidate]:
        """Return search results for a title name."""
        ...

    def details(self, kind: TitleKind, tmdb_id: int) -> Title:
        """Return the details of one title."""
        ...


def create_client(access_token: str) -> httpx.Client:
    """Create the HTTP client used for TMDB requests."""
    return httpx.Client(
        base_url=BASE_URL,
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=REQUEST_TIMEOUT_SECONDS,
    )


def poster_url(path: str, size: str) -> str:
    """Build the address of a TMDB poster image."""
    return f"{IMAGE_BASE_URL}/{size}{path}"


def _as_dict(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise CatalogError(UNREADABLE_RESPONSE)
    return cast(dict[str, Any], value)


def _as_items(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise CatalogError(UNREADABLE_RESPONSE)
    return [_as_dict(item) for item in value]


def _required_text(data: dict[str, Any], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str):
        raise CatalogError(UNREADABLE_RESPONSE)
    return value


def _optional_text(data: dict[str, Any], key: str) -> str | None:
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise CatalogError(UNREADABLE_RESPONSE)
    return value or None


def _wait_seconds(value: str | None) -> float:
    if value is None:
        return 0.0
    try:
        seconds = float(value)
    except ValueError:
        try:
            when = parsedate_to_datetime(value)
        except (TypeError, ValueError):
            return 0.0
        if when.tzinfo is None:
            when = when.replace(tzinfo=UTC)
        seconds = (when - datetime.now(UTC)).total_seconds()
    if not math.isfinite(seconds):
        return 0.0
    return min(max(seconds, 0.0), MAX_RETRY_WAIT_SECONDS)


def _certification_from_releases(releases: list[dict[str, Any]]) -> str | None:
    certifications = []
    for release in releases:
        certification = release.get("certification")
        if isinstance(certification, str) and certification.strip():
            certifications.append((release.get("type"), certification.strip()))
    for release_type, certification in certifications:
        if release_type == THEATRICAL_RELEASE_TYPE:
            return certification
    if certifications:
        return certifications[0][1]
    return None


def _movie_certification(data: dict[str, Any]) -> str | None:
    raw_release_dates = data.get("release_dates")
    if raw_release_dates is None:
        return None
    results = _as_items(_as_dict(raw_release_dates).get("results"))
    by_country: dict[str, list[dict[str, Any]]] = {}
    for entry in results:
        country = entry.get("iso_3166_1")
        releases = entry.get("release_dates")
        if isinstance(country, str) and releases is not None:
            by_country.setdefault(country, []).extend(_as_items(releases))
    for country in RATING_COUNTRIES:
        certification = _certification_from_releases(by_country.get(country, []))
        if certification is not None:
            return certification
    return None


def _tv_certification(data: dict[str, Any]) -> str | None:
    raw_content_ratings = data.get("content_ratings")
    if raw_content_ratings is None:
        return None
    results = _as_items(_as_dict(raw_content_ratings).get("results"))
    for country in RATING_COUNTRIES:
        for entry in results:
            rating = entry.get("rating")
            if entry.get("iso_3166_1") == country and isinstance(rating, str) and rating.strip():
                return rating.strip()
    return None


def _runtime_minutes(value: Any) -> timedelta | None:
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return timedelta(minutes=value)
    return None


class TmdbCatalog:
    """A title catalog backed by TMDB's v3 API."""

    def __init__(
        self,
        client: httpx.Client,
        poster_language: str = "en-CA",
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._client = client
        self._poster_language = poster_language
        self._sleep = sleep

    def _send(self, path: str, params: dict[str, str | int]) -> httpx.Response:
        try:
            return self._client.get(path, params=params)
        except httpx.HTTPError:
            raise CatalogError("Could not reach TMDB") from None

    def _get_json(self, path: str, params: dict[str, str | int]) -> dict[str, Any]:
        response = self._send(path, params)
        if response.status_code == TOO_MANY_REQUESTS:
            wait = _wait_seconds(response.headers.get("Retry-After"))
            self._sleep(wait)
            response = self._send(path, params)
        if not response.is_success:
            raise CatalogError(f"TMDB returned status {response.status_code}")
        try:
            data: Any = response.json()
        except ValueError:
            raise CatalogError(UNREADABLE_RESPONSE) from None
        return _as_dict(data)

    def _parse_candidate(self, item: dict[str, Any], kind: TitleKind) -> Candidate:
        tmdb_id = item.get("id")
        if not isinstance(tmdb_id, int) or isinstance(tmdb_id, bool):
            raise CatalogError(UNREADABLE_RESPONSE)
        if kind is TitleKind.MOVIE:
            name = _required_text(item, "title")
            original_name = _required_text(item, "original_title")
            year = year_from_date(item.get("release_date"))
        else:
            name = _required_text(item, "name")
            original_name = _required_text(item, "original_name")
            year = year_from_date(item.get("first_air_date"))
        return Candidate(
            kind=kind,
            tmdb_id=tmdb_id,
            name=name,
            original_name=original_name,
            year=year,
            poster_path=_optional_text(item, "poster_path"),
        )

    def _search_language(
        self, path: str, name: str, language: str, kind: TitleKind | None
    ) -> list[Candidate]:
        data = self._get_json(
            path,
            {
                "query": name,
                "language": language,
                "page": FIRST_PAGE,
                "include_adult": ADULT_FILTER,
            },
        )
        raw_results = data.get("results")
        if not isinstance(raw_results, list):
            raise CatalogError(UNREADABLE_RESPONSE)
        candidates: list[Candidate] = []
        for raw in raw_results:
            try:
                item = _as_dict(raw)
                item_kind = kind
                if kind is None:
                    media_type = item.get("media_type")
                    if media_type == TitleKind.MOVIE:
                        item_kind = TitleKind.MOVIE
                    elif media_type == TitleKind.TV:
                        item_kind = TitleKind.TV
                if item_kind is not None:
                    candidates.append(self._parse_candidate(item, item_kind))
            except CatalogError:
                continue
        return candidates

    def search(self, name: str, kind: TitleKind | None) -> list[Candidate]:
        """Search movies, TV, or both in English and French Canada."""
        if kind is TitleKind.MOVIE:
            path = "/search/movie"
        elif kind is TitleKind.TV:
            path = "/search/tv"
        else:
            path = "/search/multi"
        found: list[Candidate] = []
        seen: set[tuple[TitleKind, int, str]] = set()
        for language in SEARCH_LANGUAGES:
            for candidate in self._search_language(path, name, language, kind):
                key = (candidate.kind, candidate.tmdb_id, candidate.name)
                if key not in seen:
                    seen.add(key)
                    found.append(candidate)
        return found

    def details(self, kind: TitleKind, tmdb_id: int) -> Title:
        """Fetch one title's details in the poster language."""
        if kind is TitleKind.MOVIE:
            path = f"/movie/{tmdb_id}"
            append = "release_dates"
        else:
            path = f"/tv/{tmdb_id}"
            append = "content_ratings"
        data = self._get_json(
            path,
            {"append_to_response": append, "language": self._poster_language},
        )
        if kind is TitleKind.MOVIE:
            name = _required_text(data, "title")
            year = year_from_date(data.get("release_date"))
            runtime = _runtime_minutes(data.get("runtime"))
            certification = _movie_certification(data)
        else:
            name = _required_text(data, "name")
            year = year_from_date(data.get("first_air_date"))
            runtime = None
            certification = _tv_certification(data)
        return Title(
            kind=kind,
            tmdb_id=tmdb_id,
            name=name,
            year=year,
            runtime=runtime,
            certification=certification,
            poster_path=_optional_text(data, "poster_path"),
        )
