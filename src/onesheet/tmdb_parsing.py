"""Read and validate the answers TMDB sends."""

from __future__ import annotations

import math
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime
from typing import Any, cast

from onesheet.dates import year_from_date
from onesheet.titles import Candidate, Title, TitleKind
from onesheet.tmdb_images import DEFAULT_IMAGE_LANGUAGE, other_poster_paths

UNREADABLE_RESPONSE = "TMDB sent an unreadable response"
RATING_COUNTRIES = ("CA", "US")
THEATRICAL_RELEASE_TYPE = 3
LIMITED_THEATRICAL_RELEASE_TYPE = 2
MAX_RETRY_WAIT_SECONDS = 10.0
TV_MEDIA_TYPE = "tv"
MOVIE_MEDIA_TYPE = "movie"
DATE_LENGTH = 10


class CatalogError(Exception):
    """A catalog request failed or returned something unreadable."""


class CatalogNotFoundError(CatalogError):
    """TMDB no longer has the requested title."""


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


def wait_seconds(value: str | None) -> float:
    """Read a Retry-After value, capped so a request never waits too long."""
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


def _releases_by_country(data: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    raw_release_dates = data.get("release_dates")
    if raw_release_dates is None:
        return {}
    results = _as_items(_as_dict(raw_release_dates).get("results"))
    by_country: dict[str, list[dict[str, Any]]] = {}
    for entry in results:
        country = entry.get("iso_3166_1")
        releases = entry.get("release_dates")
        if isinstance(country, str) and releases is not None:
            by_country.setdefault(country, []).extend(_as_items(releases))
    return by_country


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


def movie_certification(data: dict[str, Any]) -> str | None:
    by_country = _releases_by_country(data)
    for country in RATING_COUNTRIES:
        certification = _certification_from_releases(by_country.get(country, []))
        if certification is not None:
            return certification
    return None


def _date_from_text(value: Any) -> date | None:
    if not isinstance(value, str):
        return None
    text = value[:DATE_LENGTH]
    if len(text) < DATE_LENGTH:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _release_date_from_releases(releases: list[dict[str, Any]]) -> date | None:
    for release_type in (THEATRICAL_RELEASE_TYPE, LIMITED_THEATRICAL_RELEASE_TYPE):
        for release in releases:
            if release.get("type") == release_type:
                value = _date_from_text(release.get("release_date"))
                if value is not None:
                    return value
    return None


def movie_release_date(data: dict[str, Any]) -> date | None:
    by_country = _releases_by_country(data)
    for country in RATING_COUNTRIES:
        value = _release_date_from_releases(by_country.get(country, []))
        if value is not None:
            return value
    return None


def tv_certification(data: dict[str, Any]) -> str | None:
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


def parse_candidate(item: dict[str, Any], kind: TitleKind) -> Candidate:
    """Read one search result."""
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


def _kind_for(item: dict[str, Any], kind: TitleKind | None) -> TitleKind | None:
    if kind is not None:
        return kind
    media_type = item.get("media_type")
    if media_type == MOVIE_MEDIA_TYPE:
        return TitleKind.MOVIE
    if media_type == TV_MEDIA_TYPE:
        return TitleKind.TV
    return None


def parse_search_results(data: dict[str, Any], kind: TitleKind | None) -> list[Candidate]:
    """Read a search answer, skipping malformed results."""
    raw_results = data.get("results")
    if not isinstance(raw_results, list):
        raise CatalogError(UNREADABLE_RESPONSE)
    candidates: list[Candidate] = []
    for raw in raw_results:
        try:
            item = _as_dict(raw)
            item_kind = _kind_for(item, kind)
            if item_kind is not None:
                candidates.append(parse_candidate(item, item_kind))
        except CatalogError:
            continue
    return candidates


def parse_details(
    data: dict[str, Any],
    kind: TitleKind,
    tmdb_id: int,
    language: str = DEFAULT_IMAGE_LANGUAGE,
) -> Title:
    """Read a title's details."""
    poster_path = _optional_text(data, "poster_path")
    other_paths = other_poster_paths(data, poster_path, language)
    if kind is TitleKind.MOVIE:
        name = _required_text(data, "title")
        year = year_from_date(data.get("release_date"))
        runtime = _runtime_minutes(data.get("runtime"))
        certification = movie_certification(data)
        release_date = movie_release_date(data)
    else:
        name = _required_text(data, "name")
        year = year_from_date(data.get("first_air_date"))
        runtime = None
        certification = tv_certification(data)
        release_date = None
    return Title(
        kind=kind,
        tmdb_id=tmdb_id,
        name=name,
        year=year,
        runtime=runtime,
        certification=certification,
        poster_path=poster_path,
        release_date=release_date,
        other_poster_paths=other_paths,
    )
