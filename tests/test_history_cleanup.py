"""Tests for deleting cached titles and markers when history is removed."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from history_helpers import LIGHTHOUSE_ID, MINUTE, START, make_play
from idle_helpers import make_title

from onesheet.database import open_database
from onesheet.history import History
from onesheet.title_cache import TitleCache
from onesheet.titles import TitleKind


def test_purge_deletes_cached_title_in_every_language_and_the_marker(
    tmp_path: Path,
) -> None:
    path = tmp_path / "onesheet.db"
    connection = open_database(path)
    cache = TitleCache(connection)
    history = History(connection)
    title = make_title(LIGHTHOUSE_ID, "Zebra Moonlight", certification="PG")
    cache.save_title(title, "en-CA", START)
    cache.save_title(title, "fr-CA", START)
    history.save(
        make_play(
            "playing",
            tmdb_id=LIGHTHOUSE_ID,
            reported_title="Zebra Moonlight",
            last_shown_at=START + 10 * MINUTE,
        )
    )
    removed_at = START + 11 * MINUTE
    history.remove(TitleKind.MOVIE, LIGHTHOUSE_ID, removed_at)
    early = removed_at + timedelta(minutes=9, seconds=59)
    history.purge(early)
    still_cached = cache.get_title(TitleKind.MOVIE, LIGHTHOUSE_ID, "en-CA", early)
    history.purge(removed_at + timedelta(minutes=10))
    titles = history.titles()
    cached_en = cache.get_title(TitleKind.MOVIE, LIGHTHOUSE_ID, "en-CA", removed_at)
    cached_fr = cache.get_title(TitleKind.MOVIE, LIGHTHOUSE_ID, "fr-CA", removed_at)
    title_rows = connection.execute(
        "SELECT COUNT(*) FROM title_cache WHERE tmdb_id = ?", (LIGHTHOUSE_ID,)
    ).fetchone()[0]
    marker_rows = connection.execute("SELECT COUNT(*) FROM hidden_titles").fetchone()[0]
    connection.close()

    assert still_cached == title
    assert titles == []
    assert cached_en is None
    assert cached_fr is None
    assert title_rows == 0
    assert marker_rows == 0
    assert b"Zebra Moonlight" not in path.read_bytes()


def test_purge_keeps_a_cached_title_that_is_in_a_cached_list(
    tmp_path: Path,
) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    try:
        cache = TitleCache(connection)
        history = History(connection)
        title = make_title(LIGHTHOUSE_ID, "Zebra Moonlight", certification="PG")
        cache.save_title(title, "en-CA", START)
        cache.save_list("coming-soon", [LIGHTHOUSE_ID], START)
        history.save(
            make_play(
                "playing",
                tmdb_id=LIGHTHOUSE_ID,
                last_shown_at=START + 10 * MINUTE,
            )
        )
        removed_at = START + 11 * MINUTE
        history.remove(TitleKind.MOVIE, LIGHTHOUSE_ID, removed_at)
        history.purge(removed_at + timedelta(minutes=10))
        kept = cache.get_title(TitleKind.MOVIE, LIGHTHOUSE_ID, "en-CA", removed_at)
        titles = history.titles()
        marker_rows = connection.execute("SELECT COUNT(*) FROM hidden_titles").fetchone()[0]
    finally:
        connection.close()

    assert kept == title
    assert titles == []
    assert marker_rows == 0


def test_clear_deletes_cached_titles_at_once(tmp_path: Path) -> None:
    path = tmp_path / "onesheet.db"
    connection = open_database(path)
    cache = TitleCache(connection)
    history = History(connection)
    title = make_title(LIGHTHOUSE_ID, "Zebra Moonlight", certification="PG")
    cache.save_title(title, "en-CA", START)
    cache.save_title(title, "fr-CA", START)
    history.save(
        make_play(
            "playing",
            tmdb_id=LIGHTHOUSE_ID,
            reported_title="Zebra Moonlight",
            last_shown_at=START + 10 * MINUTE,
        )
    )
    history.clear(START + 11 * MINUTE)
    title_rows = connection.execute(
        "SELECT COUNT(*) FROM title_cache WHERE tmdb_id = ?", (LIGHTHOUSE_ID,)
    ).fetchone()[0]
    connection.close()

    assert title_rows == 0
    assert b"Zebra Moonlight" not in path.read_bytes()


def test_purge_deletes_a_title_saved_in_the_cache_after_clear(tmp_path: Path) -> None:
    path = tmp_path / "onesheet.db"
    connection = open_database(path)
    try:
        cache = TitleCache(connection)
        history = History(connection)
        title = make_title(LIGHTHOUSE_ID, "Zebra Moonlight", certification="PG")
        history.save(
            make_play(
                "playing",
                tmdb_id=LIGHTHOUSE_ID,
                reported_title="Zebra Moonlight",
                last_shown_at=START + 10 * MINUTE,
            )
        )
        clear_at = START + 11 * MINUTE
        history.clear(clear_at)
        cache.save_title(title, "en-CA", START + 12 * MINUTE)
        cache.save_title(title, "fr-CA", START + 12 * MINUTE)
        cached_before = cache.get_title(
            TitleKind.MOVIE, LIGHTHOUSE_ID, "en-CA", START + 12 * MINUTE
        )
        history.purge(clear_at + timedelta(minutes=10))
        title_rows = connection.execute(
            "SELECT COUNT(*) FROM title_cache WHERE tmdb_id = ?", (LIGHTHOUSE_ID,)
        ).fetchone()[0]
        marker_rows = connection.execute("SELECT COUNT(*) FROM hidden_titles").fetchone()[0]
    finally:
        connection.close()

    assert cached_before == title
    assert title_rows == 0
    assert marker_rows == 0
    assert b"Zebra Moonlight" not in path.read_bytes()


def test_a_title_removed_during_a_long_film_does_not_come_back_when_it_ends(
    tmp_path: Path,
) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    try:
        history = History(connection)
        history.save(
            make_play(
                "playing",
                tmdb_id=LIGHTHOUSE_ID,
                started_at=START,
                last_shown_at=START + 10 * MINUTE,
            )
        )
        removed_at = START + 11 * MINUTE
        history.remove(TitleKind.MOVIE, LIGHTHOUSE_ID, removed_at)
        playing = (TitleKind.MOVIE, LIGHTHOUSE_ID)
        history.purge(removed_at + timedelta(minutes=10), playing)
        markers_during = connection.execute("SELECT COUNT(*) FROM hidden_titles").fetchone()[0]
        history.save(
            make_play(
                "playing",
                tmdb_id=LIGHTHOUSE_ID,
                started_at=START,
                last_shown_at=START + 71 * MINUTE,
                counted=timedelta(minutes=71),
            )
        )
        at_end = history.titles()
        history.purge(START + 72 * MINUTE)
        markers_after = connection.execute("SELECT COUNT(*) FROM hidden_titles").fetchone()[0]
        history.save(
            make_play(
                "later",
                tmdb_id=LIGHTHOUSE_ID,
                started_at=START + 80 * MINUTE,
                last_shown_at=START + 90 * MINUTE,
            )
        )
        after_later = history.titles()
    finally:
        connection.close()

    assert markers_during == 1
    assert at_end == []
    assert markers_after == 0
    assert len(after_later) == 1
    assert after_later[0].tmdb_id == LIGHTHOUSE_ID
