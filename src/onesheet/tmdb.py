"""Search TMDB and fetch title details."""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import date
from typing import Any, Protocol

import httpx

from onesheet.titles import Candidate, Title, TitleKind
from onesheet.tmdb_images import image_language_code
from onesheet.tmdb_parsing import (
    UNREADABLE_RESPONSE,
    CatalogError,
    CatalogNotFoundError,
    parse_details,
    parse_search_results,
    wait_seconds,
)

BASE_URL = "https://api.themoviedb.org/3"
IMAGE_BASE_URL = "https://image.tmdb.org/t/p"
POSTER_LANGUAGE = "en-CA"
SEARCH_LANGUAGES = (POSTER_LANGUAGE, "fr-CA")
REQUEST_TIMEOUT_SECONDS = 10.0
ADULT_FILTER = "false"
FIRST_PAGE = 1
DISCOVER_PAGE_COUNT = 3
TOO_MANY_REQUESTS = 429
NOT_FOUND = 404
OK_STATUS = 200
UNAUTHORIZED = 401
DISCOVER_REGION = "CA"
DISCOVER_RELEASE_TYPES = "3|2"
DISCOVER_SORT = "popularity.desc"
SHORT_KEY_LENGTH = 32
MIN_KEY_LENGTH = 8
HEX_DIGITS = frozenset("0123456789abcdef")
FIRST_VISIBLE_ASCII = "!"
LAST_VISIBLE_ASCII = "~"
MAX_KEY_LENGTH = 1000
AUTHENTICATION_PATH = "/authentication"
KEY_REFUSED_MESSAGE = "TMDB refused this key. Copy it again."
SHORT_KEY_MESSAGE = "This is the shorter code. Copy the API Read Access Token, the longer one."
BAD_KEY_MESSAGE = "This doesn't look like a TMDB key. Copy it again."
UNREACHABLE_MESSAGE = "TMDB could not be reached. Try again."


class Catalog(Protocol):
    """What matching needs from a title catalog."""

    def search(self, name: str, kind: TitleKind | None) -> list[Candidate]:
        """Return search results for a title name."""
        ...

    def details(self, kind: TitleKind, tmdb_id: int) -> Title:
        """Return the details of one title."""
        ...


def create_client(
    access_token: str,
    transport: httpx.BaseTransport | None = None,
) -> httpx.Client:
    """Create the HTTP client used for TMDB requests."""
    return httpx.Client(
        base_url=BASE_URL,
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=REQUEST_TIMEOUT_SECONDS,
        transport=transport,
    )


def create_image_client(transport: httpx.BaseTransport | None = None) -> httpx.Client:
    """Create the HTTP client for TMDB images, without the TMDB token."""
    return httpx.Client(timeout=REQUEST_TIMEOUT_SECONDS, transport=transport)


def _is_short_code(value: str) -> bool:
    return len(value) == SHORT_KEY_LENGTH and all(ch.lower() in HEX_DIGITS for ch in value)


def _valid_key_format(value: str) -> bool:
    return MIN_KEY_LENGTH <= len(value) <= MAX_KEY_LENGTH and all(
        FIRST_VISIBLE_ASCII <= ch <= LAST_VISIBLE_ASCII for ch in value
    )


def needs_tmdb_check(token: str) -> bool:
    """Return whether a token has a key's format and is not the shorter code."""
    value = token.strip()
    return _valid_key_format(value) and not _is_short_code(value)


def check_token(token: str, transport: httpx.BaseTransport | None = None) -> str | None:
    """Ask TMDB whether a key is valid; return a sentence when it is not."""
    value = token.strip()
    if _is_short_code(value):
        return SHORT_KEY_MESSAGE
    if not _valid_key_format(value):
        return BAD_KEY_MESSAGE
    try:
        with create_client(value, transport=transport) as client:
            response = client.get(AUTHENTICATION_PATH)
    except httpx.HTTPError:
        return UNREACHABLE_MESSAGE
    if response.status_code == OK_STATUS:
        return None
    if response.status_code == UNAUTHORIZED:
        return KEY_REFUSED_MESSAGE
    return UNREACHABLE_MESSAGE


def poster_url(path: str, size: str) -> str:
    """Build the address of a TMDB poster image."""
    return f"{IMAGE_BASE_URL}/{size}{path}"


class TmdbCatalog:
    """A title catalog backed by TMDB's v3 API."""

    def __init__(
        self,
        client: httpx.Client,
        poster_language: str = POSTER_LANGUAGE,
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
            wait = wait_seconds(response.headers.get("Retry-After"))
            self._sleep(wait)
            response = self._send(path, params)
        if response.status_code == NOT_FOUND:
            raise CatalogNotFoundError(f"TMDB returned status {response.status_code}")
        if not response.is_success:
            raise CatalogError(f"TMDB returned status {response.status_code}")
        try:
            data: Any = response.json()
        except ValueError:
            raise CatalogError(UNREADABLE_RESPONSE) from None
        if not isinstance(data, dict):
            raise CatalogError(UNREADABLE_RESPONSE)
        return data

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
        return parse_search_results(data, kind)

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
            append = "release_dates,images"
        else:
            path = f"/tv/{tmdb_id}"
            append = "content_ratings,images"
        data = self._get_json(
            path,
            {
                "append_to_response": append,
                "include_image_language": f"{image_language_code(self._poster_language)},null",
                "language": self._poster_language,
            },
        )
        return parse_details(data, kind, tmdb_id, self._poster_language)

    def released_between(self, first: date, last: date) -> list[Candidate]:
        """Return movies released between two dates, from the first three pages."""
        found: list[Candidate] = []
        for page in range(FIRST_PAGE, FIRST_PAGE + DISCOVER_PAGE_COUNT):
            data = self._get_json(
                "/discover/movie",
                {
                    "region": DISCOVER_REGION,
                    "with_release_type": DISCOVER_RELEASE_TYPES,
                    "release_date.gte": first.isoformat(),
                    "release_date.lte": last.isoformat(),
                    "sort_by": DISCOVER_SORT,
                    "include_adult": ADULT_FILTER,
                    "language": self._poster_language,
                    "page": page,
                },
            )
            found.extend(parse_search_results(data, TitleKind.MOVIE))
        return found
