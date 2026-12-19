"""Tests for the TMDB title and list cache."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from onesheet.database import open_database
from onesheet.dates import utc_text
from onesheet.title_cache import TitleCache
from onesheet.titles import Title, TitleKind

START = datetime(2026, 12, 20, 19, 30, tzinfo=UTC)
TITLE_ID = 41
_BASE_TITLE = Title(
    kind=TitleKind.MOVIE,
    tmdb_id=TITLE_ID,
    name="Copper Tide",
    year=2023,
    runtime=timedelta(minutes=117),
    certification="PG-13",
    poster_path="/copper-tide.svg",
)
TITLE = replace(
    _BASE_TITLE, release_date=date(2023, 7, 14), other_poster_paths=("/a.jpg", "/b.png")
)
OTHER_TITLE = Title(
    kind=TitleKind.TV,
    tmdb_id=52,
    name="Hollow Orbit",
    year=2024,
    certification="14+",
    poster_path="/hollow-orbit.svg",
)
LANGUAGE = "en-CA"


def _cache(tmp_path: Path) -> tuple[TitleCache, sqlite3.Connection]:
    connection = open_database(tmp_path / "onesheet.db")
    return TitleCache(connection), connection


def test_a_title_round_trips_by_kind_identifier_and_language(tmp_path: Path) -> None:
    cache, connection = _cache(tmp_path)
    try:
        cache.save_title(TITLE, LANGUAGE, START)
        loaded = cache.get_title(TitleKind.MOVIE, TITLE_ID, LANGUAGE, START)
        other_language = cache.get_title(TitleKind.MOVIE, TITLE_ID, "fr-CA", START)
        other_kind = cache.get_title(TitleKind.TV, TITLE_ID, LANGUAGE, START)
        other_id = cache.get_title(TitleKind.MOVIE, TITLE_ID + 1, LANGUAGE, START)
    finally:
        connection.close()

    assert loaded == TITLE
    assert other_language is None
    assert other_kind is None
    assert other_id is None


def test_saving_a_title_again_replaces_it_and_its_fetch_time(tmp_path: Path) -> None:
    cache, connection = _cache(tmp_path)
    try:
        cache.save_title(TITLE, LANGUAGE, START)
        changed = Title(
            kind=TitleKind.MOVIE,
            tmdb_id=TITLE_ID,
            name="Copper Tide",
            year=2023,
            runtime=None,
            certification="G",
            poster_path=None,
            release_date=None,
        )
        cache.save_title(changed, LANGUAGE, START + timedelta(days=10))
        loaded = cache.get_title(TitleKind.MOVIE, TITLE_ID, LANGUAGE, START + timedelta(days=10))
        count = connection.execute("SELECT COUNT(*) FROM title_cache").fetchone()[0]
    finally:
        connection.close()

    assert loaded == changed
    assert count == 1


def test_a_list_round_trips_by_name(tmp_path: Path) -> None:
    cache, connection = _cache(tmp_path)
    try:
        cache.save_list("coming-soon", [11, 22, 33], START)
        cache.save_list("empty", [], START)
        loaded = cache.get_list("coming-soon", START)
        empty = cache.get_list("empty", START)
        missing = cache.get_list("unknown", START)
    finally:
        connection.close()

    assert loaded == [11, 22, 33]
    assert empty == []
    assert missing is None


def test_saving_a_list_again_replaces_it_and_its_fetch_time(tmp_path: Path) -> None:
    cache, connection = _cache(tmp_path)
    try:
        cache.save_list("coming-soon", [11], START)
        cache.save_list("coming-soon", [22, 33], START + timedelta(days=10))
        loaded = cache.get_list("coming-soon", START + timedelta(days=10))
        count = connection.execute("SELECT COUNT(*) FROM list_cache").fetchone()[0]
    finally:
        connection.close()

    assert loaded == [22, 33]
    assert count == 1


def test_saving_a_list_rejects_values_that_are_not_tmdb_identifiers(
    tmp_path: Path,
) -> None:
    cache, connection = _cache(tmp_path)
    try:
        with pytest.raises(ValueError):
            cache.save_list("bad", [1, True], START)
        bad_values: list[Any] = ["11"]
        with pytest.raises(ValueError):
            cache.save_list("bad", bad_values, START)
    finally:
        connection.close()


def test_entries_are_returned_at_one_hundred_forty_nine_days(tmp_path: Path) -> None:
    cache, connection = _cache(tmp_path)
    try:
        cache.save_title(TITLE, LANGUAGE, START)
        cache.save_list("coming-soon", [TITLE_ID], START)
        at_149 = START + timedelta(days=149)
        title = cache.get_title(TitleKind.MOVIE, TITLE_ID, LANGUAGE, at_149)
        identifiers = cache.get_list("coming-soon", at_149)
        cache.purge(at_149)
        still_cached = cache.get_title(TitleKind.MOVIE, TITLE_ID, LANGUAGE, at_149)
    finally:
        connection.close()

    assert title == TITLE
    assert identifiers == [TITLE_ID]
    assert still_cached == TITLE


def test_entries_are_never_returned_at_one_hundred_fifty_days_and_purge_deletes_them(
    tmp_path: Path,
) -> None:
    cache, connection = _cache(tmp_path)
    try:
        cache.save_title(TITLE, LANGUAGE, START)
        cache.save_list("coming-soon", [TITLE_ID], START)
        at_150 = START + timedelta(days=150)
        assert cache.get_title(TitleKind.MOVIE, TITLE_ID, LANGUAGE, at_150) is None
        assert cache.get_list("coming-soon", at_150) is None
        before_purge = connection.execute("SELECT COUNT(*) FROM title_cache").fetchone()[0]
        cache.purge(at_150)
        titles = connection.execute("SELECT COUNT(*) FROM title_cache").fetchone()[0]
        lists = connection.execute("SELECT COUNT(*) FROM list_cache").fetchone()[0]
    finally:
        connection.close()

    assert before_purge == 1
    assert titles == 0
    assert lists == 0


@pytest.mark.parametrize(
    "value",
    [
        "not json",
        json.dumps({"kind": "movie", "name": "Only a name"}),
        json.dumps({"kind": "movie", "tmdb_id": 1, "name": "Extra", "extra": 1}),
        json.dumps(
            {
                "kind": "movie",
                "tmdb_id": 1,
                "name": "Bad runtime",
                "year": 2024,
                "runtime_seconds": "long",
                "certification": None,
                "poster_path": None,
                "release_date": None,
                "other_poster_paths": [],
            }
        ),
        json.dumps(
            {
                "kind": "movie",
                "tmdb_id": 1,
                "name": "Bad date",
                "year": 2024,
                "runtime_seconds": None,
                "certification": None,
                "poster_path": None,
                "release_date": "not-a-date",
                "other_poster_paths": [],
            }
        ),
        json.dumps(
            {
                "kind": "movie",
                "tmdb_id": 1,
                "name": "Bad posters",
                "year": 2024,
                "runtime_seconds": None,
                "certification": None,
                "poster_path": None,
                "release_date": None,
                "other_poster_paths": "/one.jpg",
            }
        ),
    ],
)
def test_an_unreadable_title_counts_as_missing(tmp_path: Path, value: str) -> None:
    cache, connection = _cache(tmp_path)
    try:
        connection.execute(
            "INSERT INTO title_cache (kind, tmdb_id, language, value, fetched_at) "
            "VALUES (?, ?, ?, ?, ?)",
            ("movie", 1, LANGUAGE, value, utc_text(START)),
        )
        assert cache.get_title(TitleKind.MOVIE, 1, LANGUAGE, START) is None
    finally:
        connection.close()


@pytest.mark.parametrize("value", ["not json", "{}", "[1, true]", '["1"]'])
def test_an_unreadable_list_counts_as_missing(tmp_path: Path, value: str) -> None:
    cache, connection = _cache(tmp_path)
    try:
        connection.execute(
            "INSERT INTO list_cache (name, identifiers, fetched_at) VALUES (?, ?, ?)",
            ("coming-soon", value, utc_text(START)),
        )
        assert cache.get_list("coming-soon", START) is None
    finally:
        connection.close()


def test_an_unreadable_fetch_time_counts_as_missing(tmp_path: Path) -> None:
    cache, connection = _cache(tmp_path)
    try:
        cache.save_title(TITLE, LANGUAGE, START)
        cache.save_list("coming-soon", [TITLE_ID], START)
        connection.execute("UPDATE title_cache SET fetched_at = ?", ("not a time",))
        connection.execute("UPDATE list_cache SET fetched_at = ?", ("not a time",))
        assert cache.get_title(TitleKind.MOVIE, TITLE_ID, LANGUAGE, START) is None
        assert cache.get_list("coming-soon", START) is None
    finally:
        connection.close()


def test_the_cached_title_holds_only_tmdb_fields(tmp_path: Path) -> None:
    cache, connection = _cache(tmp_path)
    try:
        cache.save_title(OTHER_TITLE, LANGUAGE, START)
        stored = connection.execute("SELECT value FROM title_cache").fetchone()[0]
    finally:
        connection.close()

    assert tuple(sorted(json.loads(stored))) == (
        "certification",
        "kind",
        "name",
        "other_poster_paths",
        "poster_path",
        "release_date",
        "runtime_seconds",
        "tmdb_id",
        "year",
    )
