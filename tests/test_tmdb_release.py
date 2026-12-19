"""Tests for release dates and released_between from TMDB."""

from __future__ import annotations

from datetime import date
from typing import Any

import httpx
import pytest
from tmdb_helpers import json_response, make_catalog

from onesheet.titles import TitleKind
from onesheet.tmdb_parsing import CatalogError

MOVIE_YEAR = 2024
RELEASE_YEAR = 2027


def _release(
    release_type: int,
    value: str,
    certification: str = "",
) -> dict[str, Any]:
    return {
        "type": release_type,
        "release_date": value,
        "certification": certification,
    }


def _movie_payload(release_results: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "title": "The Last Lighthouse",
        "release_date": "2024-05-03",
        "release_dates": {"results": release_results},
    }


@pytest.mark.parametrize(
    ("release_results", "expected"),
    [
        (
            [
                {
                    "iso_3166_1": "CA",
                    "release_dates": [_release(3, "2024-05-03T00:00:00.000Z")],
                }
            ],
            date(2024, 5, 3),
        ),
        (
            [
                {
                    "iso_3166_1": "CA",
                    "release_dates": [
                        _release(2, "2024-04-20T00:00:00.000Z"),
                        _release(3, "2024-05-03T00:00:00.000Z"),
                    ],
                }
            ],
            date(2024, 5, 3),
        ),
        (
            [
                {
                    "iso_3166_1": "CA",
                    "release_dates": [_release(2, "2024-04-20T00:00:00.000Z")],
                },
                {
                    "iso_3166_1": "US",
                    "release_dates": [_release(3, "2024-05-03T00:00:00.000Z")],
                },
            ],
            date(2024, 4, 20),
        ),
        (
            [
                {
                    "iso_3166_1": "CA",
                    "release_dates": [_release(4, "2024-04-20T00:00:00.000Z")],
                },
                {
                    "iso_3166_1": "US",
                    "release_dates": [_release(3, "2024-05-03T00:00:00.000Z")],
                },
            ],
            date(2024, 5, 3),
        ),
        (
            [
                {
                    "iso_3166_1": "US",
                    "release_dates": [_release(2, "2024-04-20T00:00:00.000Z")],
                }
            ],
            date(2024, 4, 20),
        ),
        (
            [
                {
                    "iso_3166_1": "CA",
                    "release_dates": [_release(4, "2024-04-20T00:00:00.000Z")],
                },
                {
                    "iso_3166_1": "US",
                    "release_dates": [_release(4, "2024-05-03T00:00:00.000Z")],
                },
            ],
            None,
        ),
        (
            [
                {
                    "iso_3166_1": "CA",
                    "release_dates": [
                        _release(3, "2024-05-03T00:00:00.000Z"),
                        _release(3, "2024-06-01T00:00:00.000Z"),
                    ],
                }
            ],
            date(2024, 5, 3),
        ),
        (
            [
                {
                    "iso_3166_1": "CA",
                    "release_dates": [_release(3, "not a date")],
                }
            ],
            None,
        ),
    ],
)
def test_movie_release_date_rules(
    release_results: list[dict[str, Any]], expected: date | None
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return json_response(_movie_payload(release_results))

    title = make_catalog(handler).details(TitleKind.MOVIE, 10)
    assert title.release_date == expected


def test_movie_without_release_dates_has_no_release_date() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return json_response({"title": "The Last Lighthouse", "release_date": "2024-05-03"})

    title = make_catalog(handler).details(TitleKind.MOVIE, 10)
    assert title.release_date is None
    assert title.year == MOVIE_YEAR


def test_release_date_uses_the_first_ten_characters() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return json_response(
            _movie_payload(
                [
                    {
                        "iso_3166_1": "CA",
                        "release_dates": [_release(3, "2024-05-03T21:35:00.000Z")],
                    }
                ]
            )
        )

    title = make_catalog(handler).details(TitleKind.MOVIE, 10)
    assert title.release_date == date(2024, 5, 3)


def test_shows_have_no_release_date() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/3/tv/55"
        return json_response(
            {
                "name": "Hollow Orbit",
                "first_air_date": "2022-02-02",
                "release_dates": {
                    "results": [
                        {
                            "iso_3166_1": "CA",
                            "release_dates": [_release(3, "2022-02-02T00:00:00.000Z")],
                        }
                    ]
                },
            }
        )

    title = make_catalog(handler).details(TitleKind.TV, 55)
    assert title.release_date is None


def test_released_between_requests_three_pages_with_every_parameter() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        page = int(request.url.params["page"])
        movie = {
            "id": 100 + page,
            "title": f"Coming Film {page}",
            "original_title": f"Coming Film {page}",
            "release_date": "2027-01-10",
            "poster_path": f"/film-{page}.jpg",
        }
        return json_response({"results": [movie]})

    first = date(2026, 12, 19)
    last = date(2027, 3, 18)
    candidates = make_catalog(handler, language="fr-CA").released_between(first, last)

    assert [candidate.tmdb_id for candidate in candidates] == [101, 102, 103]
    assert [candidate.name for candidate in candidates] == [
        "Coming Film 1",
        "Coming Film 2",
        "Coming Film 3",
    ]
    assert [request.url.path for request in requests] == ["/3/discover/movie"] * 3
    assert [request.url.params["page"] for request in requests] == ["1", "2", "3"]
    for request in requests:
        params = request.url.params
        assert params["region"] == "CA"
        assert params["with_release_type"] == "3|2"
        assert params["release_date.gte"] == "2026-12-19"
        assert params["release_date.lte"] == "2027-03-18"
        assert params["sort_by"] == "popularity.desc"
        assert params["include_adult"] == "false"
        assert params["language"] == "fr-CA"
    assert candidates[0].year == RELEASE_YEAR
    assert candidates[0].poster_path == "/film-1.jpg"
    assert candidates[0].original_name == "Coming Film 1"


def test_released_between_stops_with_an_error_when_a_page_fails() -> None:
    pages: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        page = request.url.params["page"]
        pages.append(page)
        if page == "2":
            return httpx.Response(500)
        return json_response({"results": []})

    with pytest.raises(CatalogError, match="500"):
        make_catalog(handler).released_between(date(2026, 1, 1), date(2026, 2, 1))
    assert pages == ["1", "2"]
