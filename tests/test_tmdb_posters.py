"""Tests for a title's other posters and taking turns between them."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from tmdb_helpers import json_response, make_catalog

from onesheet.database import open_database
from onesheet.dates import utc_text
from onesheet.title_cache import TitleCache
from onesheet.titles import TitleKind


def _image(
    path: str,
    language: str | None = "en",
    width: int = 2000,
    average: float = 5.0,
    count: int = 10,
) -> dict[str, Any]:
    return {
        "file_path": path,
        "iso_639_1": language,
        "width": width,
        "vote_average": average,
        "vote_count": count,
    }


def test_movie_details_requests_images_in_english_and_without_text() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return json_response({"title": "The Last Lighthouse"})

    make_catalog(handler).details(TitleKind.MOVIE, 10)
    assert seen[0].url.params["append_to_response"] == "release_dates,images"
    assert seen[0].url.params["include_image_language"] == "en,null"


def test_show_details_requests_images_with_content_ratings() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return json_response({"name": "Hollow Orbit"})

    make_catalog(handler, language="fr-CA").details(TitleKind.TV, 20)
    assert seen[0].url.params["append_to_response"] == "content_ratings,images"
    assert seen[0].url.params["include_image_language"] == "fr,null"


def test_twelve_posters_in_three_languages_leave_the_best_four_english_or_blank() -> None:
    posters = [
        _image("/original.jpg", "en", 2000, 9.9, 100),
        _image("/en-1.jpg", "en", 2000, 7.0, 100),
        _image("/blank-1.jpg", None, 2000, 8.0, 50),
        _image("/en-2.jpg", "en", 1000, 8.0, 90),
        _image("/blank-2.jpg", None, 1000, 6.0, 90),
        _image("/en-3.jpg", "en", 2000, 6.0, 80),
        _image("/en-small.jpg", "en", 999, 10.0, 999),
        _image("/fr-1.jpg", "fr", 2000, 10.0, 999),
        _image("/fr-2.jpg", "fr", 2000, 9.0, 999),
        _image("/fr-3.jpg", "fr", 2000, 8.0, 999),
        _image("/fr-small.jpg", "fr", 500, 10.0, 999),
        _image("/en-tie-late.jpg", "en", 2000, 6.0, 80),
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        return json_response(
            {
                "title": "The Last Lighthouse",
                "poster_path": "/original.jpg",
                "images": {"posters": posters},
            }
        )

    title = make_catalog(handler).details(TitleKind.MOVIE, 10)
    assert title.other_poster_paths == (
        "/en-2.jpg",
        "/blank-1.jpg",
        "/en-1.jpg",
        "/blank-2.jpg",
    )


def test_other_posters_use_the_poster_language_code_not_the_region() -> None:
    posters = [
        _image("/en.jpg", "en", 2000, 10.0, 10),
        _image("/fr.jpg", "fr", 2000, 9.0, 10),
        _image("/blank.jpg", None, 2000, 8.0, 10),
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        return json_response(
            {
                "title": "Le Dernier Phare",
                "poster_path": "/main.jpg",
                "images": {"posters": posters},
            }
        )

    title = make_catalog(handler, language="fr-CA").details(TitleKind.MOVIE, 10)
    assert title.other_poster_paths == ("/fr.jpg", "/blank.jpg")


def test_malformed_images_are_skipped_and_unreadable_images_never_fail_a_title() -> None:
    posters: list[Any] = [
        "not a dict",
        {"file_path": "/missing-width.jpg", "iso_639_1": "en"},
        {**_image("/bad-width.jpg"), "width": "2000"},
        {**_image("/bool-width.jpg"), "width": True},
        _image("/good.jpg", "en", 2000, 7.0, 10),
        {**_image("/bad-vote.jpg"), "vote_average": "high"},
        {**_image("/bad-count.jpg"), "vote_count": 1.5},
        _image("", "en"),
        {**_image("/bad-language.jpg"), "iso_639_1": 3},
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        return json_response(
            {
                "title": "The Last Lighthouse",
                "poster_path": "/main.jpg",
                "images": {"posters": posters},
            }
        )

    title = make_catalog(handler).details(TitleKind.MOVIE, 10)
    assert title.name == "The Last Lighthouse"
    assert title.other_poster_paths == ("/good.jpg",)

    for images in (None, "not a dict", {"posters": "not a list"}):

        def broken(request: httpx.Request, value: Any = images) -> httpx.Response:
            return json_response(
                {
                    "title": "The Last Lighthouse",
                    "poster_path": "/main.jpg",
                    "images": value,
                }
            )

        assert make_catalog(broken).details(TitleKind.MOVIE, 10).other_poster_paths == ()


def test_an_entry_from_before_other_posters_counts_as_missing(tmp_path: Path) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    try:
        cache = TitleCache(connection)
        old = {
            "kind": "movie",
            "tmdb_id": 41,
            "name": "Copper Tide",
            "year": 2023,
            "runtime_seconds": None,
            "certification": None,
            "poster_path": "/copper-tide.svg",
            "release_date": None,
        }
        now = datetime(2026, 12, 20, 19, 30, tzinfo=UTC)
        connection.execute(
            "INSERT INTO title_cache (kind, tmdb_id, language, value, fetched_at) "
            "VALUES (?, ?, ?, ?, ?)",
            ("movie", 41, "en-CA", json.dumps(old), utc_text(now)),
        )
        loaded = cache.get_title(TitleKind.MOVIE, 41, "en-CA", now)
    finally:
        connection.close()

    assert loaded is None
