"""Regression tests from the epic 02 review for the TMDB client."""

from __future__ import annotations

import httpx
from test_tmdb import json_response, make_catalog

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
