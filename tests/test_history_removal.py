"""Tests for what happens to removed history after purge and with new plays."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from history_helpers import (
    LIGHTHOUSE_ID,
    MINUTE,
    NIGHT_EXPRESS_ID,
    START,
    make_play,
)

from onesheet.database import open_database
from onesheet.history import History
from onesheet.titles import TitleKind

TWO_TITLES = 2


def test_a_removed_play_is_gone_after_the_purge_and_not_in_the_file(
    tmp_path: Path,
) -> None:
    path = tmp_path / "onesheet.db"
    connection = open_database(path)
    try:
        history = History(connection)
        play = make_play(
            "playing",
            last_shown_at=START + 10 * MINUTE,
            reported_title="Zebra Moonlight",
        )
        history.save(play)
        removed_at = START + 11 * MINUTE
        history.remove(TitleKind.MOVIE, LIGHTHOUSE_ID, removed_at)
        history.save(make_play("playing", last_shown_at=START + 12 * MINUTE))
        early_at = removed_at + timedelta(minutes=9, seconds=59)
        history.purge(early_at)
        still_hidden = history.titles()
        purge_at = removed_at + timedelta(minutes=10)
        history.purge(purge_at)
        titles = history.titles()
        restored = history.restore(TitleKind.MOVIE, LIGHTHOUSE_ID)
    finally:
        connection.close()

    assert still_hidden == []
    assert titles == []
    assert restored is False
    assert b"Zebra Moonlight" not in path.read_bytes()


def test_a_new_play_after_removal_brings_the_title_back(tmp_path: Path) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    try:
        history = History(connection)
        history.save(make_play("old", last_shown_at=START + 10 * MINUTE))
        removed_at = START + 11 * MINUTE
        history.remove(TitleKind.MOVIE, LIGHTHOUSE_ID, removed_at)
        new_play = make_play(
            "new",
            started_at=START + 20 * MINUTE,
            last_shown_at=START + 30 * MINUTE,
        )
        history.save(new_play)
        titles = history.titles()
    finally:
        connection.close()

    assert len(titles) == 1
    assert titles[0].tmdb_id == LIGHTHOUSE_ID
    assert titles[0].play_count == 1
    assert titles[0].last_played == START + 30 * MINUTE


def test_an_unsaved_play_started_before_removal_is_not_added(
    tmp_path: Path,
) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    try:
        history = History(connection)
        history.save(make_play("older", started_at=START, last_shown_at=START + 10 * MINUTE))
        history.remove(TitleKind.MOVIE, LIGHTHOUSE_ID, START + 15 * MINUTE)
        current = make_play(
            "current",
            started_at=START + 12 * MINUTE,
            last_shown_at=START + 22 * MINUTE,
        )
        history.save(current)
        titles = history.titles()
    finally:
        connection.close()

    assert titles == []


def test_clear_keeps_the_play_in_progress_removed_when_it_ends_and_a_later_play_returns(
    tmp_path: Path,
) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    try:
        history = History(connection)
        history.save(make_play("playing", last_shown_at=START + 10 * MINUTE))
        history.clear(START + 11 * MINUTE)
        history.save(
            make_play(
                "playing",
                last_shown_at=START + 20 * MINUTE,
                counted=timedelta(minutes=20),
            )
        )
        at_end = history.titles()
        later = make_play(
            "later",
            started_at=START + 30 * MINUTE,
            last_shown_at=START + 40 * MINUTE,
        )
        history.save(later)
        after_later = history.titles()
    finally:
        connection.close()

    assert at_end == []
    assert len(after_later) == 1
    assert after_later[0].tmdb_id == LIGHTHOUSE_ID
    assert after_later[0].play_count == 1
    assert after_later[0].last_played == START + 40 * MINUTE


def test_clear_keeps_a_play_removed_when_the_service_stops(tmp_path: Path) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    try:
        history = History(connection)
        history.save(make_play("playing", last_shown_at=START + 10 * MINUTE))
        history.clear(START + 11 * MINUTE)
        history.save(
            make_play(
                "playing",
                last_shown_at=START + 15 * MINUTE,
                counted=timedelta(minutes=15),
            )
        )
        titles = history.titles()
    finally:
        connection.close()

    assert titles == []


def test_clear_deletes_history_and_leaves_markers_for_its_titles(tmp_path: Path) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    try:
        history = History(connection)
        history.save(make_play("first", last_shown_at=START + 10 * MINUTE))
        history.save(
            make_play(
                "second",
                tmdb_id=NIGHT_EXPRESS_ID,
                last_shown_at=START + 20 * MINUTE,
            )
        )
        history.remove(TitleKind.MOVIE, LIGHTHOUSE_ID, START + 30 * MINUTE)
        history.clear(START + 40 * MINUTE)
        titles = history.titles()
        restored = history.restore(TitleKind.MOVIE, LIGHTHOUSE_ID)
        rows = connection.execute("SELECT COUNT(*) FROM history").fetchone()[0]
        markers = connection.execute("SELECT COUNT(*) FROM hidden_titles").fetchone()[0]
    finally:
        connection.close()

    assert titles == []
    assert restored is False
    assert rows == 0
    assert markers == TWO_TITLES


def test_purge_keeps_visible_plays_and_waits_ten_minutes_for_hidden_ones(
    tmp_path: Path,
) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    try:
        history = History(connection)
        history.save(make_play("visible", last_shown_at=START + 10 * MINUTE))
        history.save(
            make_play(
                "hidden",
                tmdb_id=NIGHT_EXPRESS_ID,
                reported_title="Night Express",
                last_shown_at=START + 10 * MINUTE,
            )
        )
        history.remove(TitleKind.MOVIE, NIGHT_EXPRESS_ID, START)
        history.purge(START + timedelta(minutes=9, seconds=59))
        still_hidden = History(connection).restore(TitleKind.MOVIE, NIGHT_EXPRESS_ID)
        history.remove(TitleKind.MOVIE, NIGHT_EXPRESS_ID, START)
        history.purge(START + timedelta(minutes=10))
        titles = history.titles()
        gone = history.restore(TitleKind.MOVIE, NIGHT_EXPRESS_ID)
    finally:
        connection.close()

    assert still_hidden is True
    assert gone is False
    assert [title.tmdb_id for title in titles] == [LIGHTHOUSE_ID]
