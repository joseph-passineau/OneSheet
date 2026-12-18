"""Regression tests from the epic 02 review for the TMDB client."""

from __future__ import annotations

import httpx
import pytest
from tmdb_helpers import json_response, make_catalog

from onesheet.titles import TitleKind


def test_unreadable_dates_are_unknown() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return json_response({"title": "The Last Lighthouse", "release_date": 2024, "runtime": 100})

    title = make_catalog(handler).details(TitleKind.MOVIE, 10)
    assert title.year is None


def test_unreadable_tv_date_is_unknown() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return json_response({"name": "Hollow Orbit", "first_air_date": ["bad"]})

    show = make_catalog(handler).details(TitleKind.TV, 20)
    assert show.year is None


@pytest.mark.parametrize("value", ["nan", "inf"])
def test_non_finite_retry_after_is_invalid(value: str) -> None:
    calls: list[httpx.Request] = []
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": value})
        return json_response({"title": "The Last Lighthouse", "runtime": 100})

    title = make_catalog(handler, sleeps=sleeps).details(TitleKind.MOVIE, 10)
    assert title.name == "The Last Lighthouse"
    assert sleeps == [0.0]


def test_search_skips_a_result_with_a_missing_field() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return json_response(
            {
                "results": [
                    {"id": 1},
                    {
                        "id": 2,
                        "title": "Night Express",
                        "original_title": "Night Express",
                        "release_date": "2019-01-01",
                    },
                ]
            }
        )

    candidates = make_catalog(handler).search("Night Express", TitleKind.MOVIE)
    assert [candidate.name for candidate in candidates] == ["Night Express"]
