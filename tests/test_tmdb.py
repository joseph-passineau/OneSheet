"""Tests for the TMDB client."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from typing import Any

import httpx
import pytest

from onesheet.titles import TitleKind
from onesheet.tmdb import BASE_URL, TmdbCatalog, create_client, poster_url
from onesheet.tmdb_parsing import CatalogError

TOKEN = "fake-read-access-token"
API = "/3"
MOVIE_YEAR = 2024
TV_YEAR = 2022
Handler = Callable[[httpx.Request], httpx.Response]
OK = 200
NOT_FOUND = 404
SERVER_ERROR = 500
TOO_MANY = 429
SEARCH_PLUS_RETRY_CALLS = 3
RETRY_CALLS = 2


def make_catalog(
    handler: Handler, *, language: str = "en-CA", sleeps: list[float] | None = None
) -> TmdbCatalog:
    client = httpx.Client(
        base_url=BASE_URL,
        headers={"Authorization": f"Bearer {TOKEN}"},
        transport=httpx.MockTransport(handler),
    )
    sleep = sleeps.append if sleeps is not None else lambda _: None
    return TmdbCatalog(client, language, sleep=sleep)


def json_response(payload: dict[str, Any], status: int = OK) -> httpx.Response:
    return httpx.Response(status, json=payload)


def test_create_client_sets_base_url_header_and_timeout() -> None:
    with create_client(TOKEN) as client:
        assert str(client.base_url).rstrip("/") == BASE_URL
        assert client.headers["Authorization"] == f"Bearer {TOKEN}"
        assert client.timeout == httpx.Timeout(10.0)


def test_search_movie_uses_both_languages_and_parses_candidate() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        movie = {
            "id": 10,
            "title": "The Last Lighthouse",
            "original_title": "The Last Lighthouse",
            "release_date": "2024-05-03",
            "poster_path": "/lighthouse.jpg",
        }
        return json_response({"results": [movie]})

    candidates = make_catalog(handler).search("The Last Lighthouse", TitleKind.MOVIE)
    assert [request.url.path for request in requests] == [
        f"{API}/search/movie",
        f"{API}/search/movie",
    ]
    assert [request.url.params["language"] for request in requests] == ["en-CA", "fr-CA"]
    assert all(request.url.params["page"] == "1" for request in requests)
    assert all(request.url.params["include_adult"] == "false" for request in requests)
    assert len(candidates) == 1
    candidate = candidates[0]
    assert (candidate.kind, candidate.tmdb_id, candidate.name) == (
        TitleKind.MOVIE,
        10,
        "The Last Lighthouse",
    )
    assert candidate.original_name == "The Last Lighthouse"
    assert candidate.year == MOVIE_YEAR
    assert candidate.poster_path == "/lighthouse.jpg"


def test_search_tv_allows_empty_date_and_missing_poster() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == f"{API}/search/tv"
        tv = {"id": 20, "name": "Hollow Orbit", "original_name": "Hollow Orbit"}
        return json_response({"results": [{**tv, "first_air_date": "", "poster_path": None}]})

    candidates = make_catalog(handler).search("Hollow Orbit", TitleKind.TV)
    assert candidates[0].year is None
    assert candidates[0].poster_path is None


def test_search_multi_skips_people() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == f"{API}/search/multi"
        movie = {
            "media_type": "movie",
            "id": 2,
            "title": "Night Express",
            "original_title": "Night Express",
        }
        tv = {
            "media_type": "tv",
            "id": 3,
            "name": "Paper Foxes",
            "original_name": "Paper Foxes",
        }
        return json_response(
            {"results": [{"media_type": "person", "id": 1, "name": "Someone"}, movie, tv]}
        )

    candidates = make_catalog(handler).search("Night Express", None)
    assert [(c.kind, c.tmdb_id) for c in candidates] == [
        (TitleKind.MOVIE, 2),
        (TitleKind.TV, 3),
    ]


def test_search_keeps_both_names_when_translations_differ() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        french = request.url.params["language"] == "fr-CA"
        name = "Le Dernier Phare" if french else "The Last Lighthouse"
        movie = {"id": 10, "title": name, "original_title": "The Last Lighthouse"}
        return json_response({"results": [movie]})

    candidates = make_catalog(handler).search("Le Dernier Phare", TitleKind.MOVIE)
    assert [c.name for c in candidates] == ["The Last Lighthouse", "Le Dernier Phare"]


def test_movie_details_parse_runtime_zero_and_theatrical_certification() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == f"{API}/movie/77"
        assert request.url.params["append_to_response"] == "release_dates"
        assert request.url.params["language"] == "fr-CA"
        payload = {
            "title": "Le Dernier Phare",
            "release_date": "2024-05-03",
            "runtime": 0,
            "poster_path": "/lighthouse-fr.jpg",
            "release_dates": {
                "results": [
                    {"iso_3166_1": "CA", "release_dates": [{"type": 4, "certification": "G"}]},
                    {"iso_3166_1": "US", "release_dates": [{"type": 3, "certification": "R"}]},
                ]
            },
        }
        return json_response(payload)

    title = make_catalog(handler, language="fr-CA").details(TitleKind.MOVIE, 77)
    assert title.name == "Le Dernier Phare"
    assert title.year == MOVIE_YEAR
    assert title.runtime is None
    assert title.certification == "G"
    assert title.poster_path == "/lighthouse-fr.jpg"


@pytest.mark.parametrize(
    ("release_results", "expected"),
    [
        (
            [
                {"iso_3166_1": "CA", "release_dates": [{"type": 4, "certification": "G"}]},
                {"iso_3166_1": "CA", "release_dates": [{"type": 3, "certification": "PG"}]},
            ],
            "PG",
        ),
        (
            [
                {"iso_3166_1": "CA", "release_dates": [{"type": 3, "certification": ""}]},
                {"iso_3166_1": "US", "release_dates": [{"type": 3, "certification": "R"}]},
            ],
            "R",
        ),
        (
            [
                {
                    "iso_3166_1": "CA",
                    "release_dates": [
                        {"type": 3, "certification": ""},
                        {"type": 4, "certification": "14+"},
                    ],
                }
            ],
            "14+",
        ),
        ([{"iso_3166_1": "CA", "release_dates": [{"type": 3, "certification": ""}]}], None),
    ],
)
def test_movie_certification_rules(
    release_results: list[dict[str, Any]], expected: str | None
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        payload = {
            "title": "The Last Lighthouse",
            "runtime": 100,
            "release_dates": {"results": release_results},
        }
        return json_response(payload)

    title = make_catalog(handler).details(TitleKind.MOVIE, 10)
    assert title.certification == expected
    assert title.runtime == timedelta(minutes=100)


@pytest.mark.parametrize(
    ("ratings", "expected"),
    [
        (
            [{"iso_3166_1": "CA", "rating": "14+"}, {"iso_3166_1": "US", "rating": "TV-PG"}],
            "14+",
        ),
        ([{"iso_3166_1": "US", "rating": "TV-PG"}], "TV-PG"),
        ([], None),
    ],
)
def test_tv_details_certification_and_no_runtime(
    ratings: list[dict[str, str]], expected: str | None
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == f"{API}/tv/55"
        assert request.url.params["append_to_response"] == "content_ratings"
        payload: dict[str, Any] = {
            "name": "Hollow Orbit",
            "first_air_date": "2022-02-02",
            "runtime": 42,
            "content_ratings": {"results": ratings},
        }
        return json_response(payload)

    title = make_catalog(handler).details(TitleKind.TV, 55)
    assert title.name == "Hollow Orbit"
    assert title.year == TV_YEAR
    assert title.runtime is None
    assert title.certification == expected


def test_search_errors_become_catalog_errors() -> None:
    def network_error(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("network down", request=request)

    def server_error(request: httpx.Request) -> httpx.Response:
        return httpx.Response(SERVER_ERROR)

    def not_found(request: httpx.Request) -> httpx.Response:
        return httpx.Response(NOT_FOUND)

    def bad_json(request: httpx.Request) -> httpx.Response:
        return httpx.Response(OK, content=b"not json")

    def bad_shape(request: httpx.Request) -> httpx.Response:
        return json_response({"results": "not a list"})

    handlers = (network_error, server_error, not_found, bad_json, bad_shape)
    for handler in handlers:
        with pytest.raises(CatalogError) as error:
            make_catalog(handler).search("Night Express", TitleKind.MOVIE)
        assert TOKEN not in str(error.value)
        assert "http" not in str(error.value).lower()


def test_429_waits_for_retry_after_and_tries_once_more() -> None:
    calls: list[httpx.Request] = []
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(TOO_MANY, headers={"Retry-After": "2"})
        return json_response({"results": []})

    catalog = make_catalog(handler, sleeps=sleeps)
    assert catalog.search("Night Express", TitleKind.MOVIE) == []
    assert len(calls) == SEARCH_PLUS_RETRY_CALLS
    assert sleeps == [2.0]


def test_429_caps_the_wait_and_does_not_retry_twice() -> None:
    calls: list[httpx.Request] = []
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(TOO_MANY, headers={"Retry-After": "120"})

    with pytest.raises(CatalogError, match="429"):
        make_catalog(handler, sleeps=sleeps).details(TitleKind.MOVIE, 10)
    assert len(calls) == RETRY_CALLS
    assert sleeps == [10.0]


def test_poster_url_builds_image_address() -> None:
    assert poster_url("/lighthouse.jpg", "w500") == "https://image.tmdb.org/t/p/w500/lighthouse.jpg"
