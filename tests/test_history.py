"""Tests for saving, listing, removing and restoring history."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from history_helpers import (
    LIGHTHOUSE_ID,
    MINUTE,
    NIGHT_EXPRESS_ID,
    START,
    TWO_TITLES,
    make_play,
)

from onesheet.database import open_database
from onesheet.history import History
from onesheet.play_counter import PlaySource
from onesheet.titles import TitleKind


def test_save_adds_a_play_and_titles_lists_it(tmp_path: Path) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    try:
        history = History(connection)
        history.save(make_play(last_shown_at=START + 10 * MINUTE))
        titles = history.titles()
    finally:
        connection.close()

    assert len(titles) == 1
    title = titles[0]
    assert title.kind is TitleKind.MOVIE
    assert title.tmdb_id == LIGHTHOUSE_ID
    assert title.reported_name == "The Last Lighthouse"
    assert title.play_count == 1
    assert title.last_played == START + 10 * MINUTE


def test_save_updates_the_same_identifier_instead_of_adding_another_play(
    tmp_path: Path,
) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    try:
        history = History(connection)
        history.save(make_play(last_shown_at=START + 10 * MINUTE))
        later = make_play(
            last_shown_at=START + 40 * MINUTE,
            counted=timedelta(minutes=40),
            reported_title="The Last Lighthouse",
        )
        history.save(later)
        titles = history.titles()
        count = connection.execute("SELECT COUNT(*) FROM history").fetchone()[0]
    finally:
        connection.close()

    assert count == 1
    assert len(titles) == 1
    assert titles[0].play_count == 1
    assert titles[0].last_played == START + 40 * MINUTE


def test_titles_are_latest_first_and_count_plays_per_title(tmp_path: Path) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    try:
        history = History(connection)
        history.save(
            make_play(
                "a1", tmdb_id=LIGHTHOUSE_ID, started_at=START, last_shown_at=START + 10 * MINUTE
            )
        )
        history.save(
            make_play(
                "b1",
                tmdb_id=NIGHT_EXPRESS_ID,
                started_at=START + 20 * MINUTE,
                last_shown_at=START + 30 * MINUTE,
                reported_title="Night Express",
            )
        )
        history.save(
            make_play(
                "a2",
                tmdb_id=LIGHTHOUSE_ID,
                started_at=START + 40 * MINUTE,
                last_shown_at=START + 50 * MINUTE,
                reported_title="The Last Lighthouse",
            )
        )
        titles = history.titles()
    finally:
        connection.close()

    assert [title.tmdb_id for title in titles] == [LIGHTHOUSE_ID, NIGHT_EXPRESS_ID]
    assert titles[0].play_count == TWO_TITLES
    assert titles[0].last_played == START + 50 * MINUTE
    assert titles[0].reported_name == "The Last Lighthouse"
    assert titles[1].play_count == 1
    assert titles[1].last_played == START + 30 * MINUTE
    assert titles[1].reported_name == "Night Express"


def test_manual_play_without_reported_name_uses_an_earlier_reported_name(
    tmp_path: Path,
) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    try:
        history = History(connection)
        history.save(make_play("cast", last_shown_at=START + 10 * MINUTE))
        history.save(
            make_play(
                "manual",
                started_at=START + 20 * MINUTE,
                last_shown_at=START + 30 * MINUTE,
                source=PlaySource.MANUAL,
                reported_title=None,
                app_name=None,
                player_name=None,
            )
        )
        titles = history.titles()
    finally:
        connection.close()

    assert titles[0].reported_name == "The Last Lighthouse"
    assert titles[0].play_count == TWO_TITLES


def test_remove_hides_all_plays_and_restore_shows_them_again(tmp_path: Path) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    try:
        history = History(connection)
        history.save(make_play("first", started_at=START, last_shown_at=START + 10 * MINUTE))
        history.save(
            make_play(
                "second",
                started_at=START + 20 * MINUTE,
                last_shown_at=START + 30 * MINUTE,
            )
        )
        history.remove(TitleKind.MOVIE, LIGHTHOUSE_ID, START + 40 * MINUTE)
        hidden = history.titles()
        restored = history.restore(TitleKind.MOVIE, LIGHTHOUSE_ID)
        after = history.titles()
        again = history.restore(TitleKind.MOVIE, LIGHTHOUSE_ID)
    finally:
        connection.close()

    assert hidden == []
    assert restored is True
    assert len(after) == 1
    assert after[0].play_count == TWO_TITLES
    assert again is False


def test_restore_is_false_for_a_title_never_removed(tmp_path: Path) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    try:
        assert History(connection).restore(TitleKind.MOVIE, 999) is False
    finally:
        connection.close()


def test_a_removed_play_stays_removed_when_it_ends_then_restore_shows_it(
    tmp_path: Path,
) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    try:
        history = History(connection)
        history.save(make_play("playing", last_shown_at=START + 10 * MINUTE))
        removed_at = START + 11 * MINUTE
        history.remove(TitleKind.MOVIE, LIGHTHOUSE_ID, removed_at)
        ended = make_play(
            "playing",
            last_shown_at=START + 12 * MINUTE,
            counted=timedelta(minutes=12),
        )
        history.save(ended)
        titles = history.titles()
        restored = history.restore(TitleKind.MOVIE, LIGHTHOUSE_ID)
        after = history.titles()
    finally:
        connection.close()

    assert titles == []
    assert restored is True
    assert len(after) == 1
    assert after[0].last_played == START + 12 * MINUTE


def test_history_survives_closing_and_reopening_the_database(tmp_path: Path) -> None:
    path = tmp_path / "onesheet.db"
    connection = open_database(path)
    History(connection).save(make_play(last_shown_at=START + 10 * MINUTE))
    connection.close()

    connection = open_database(path)
    try:
        titles = History(connection).titles()
    finally:
        connection.close()

    assert len(titles) == 1
    assert titles[0].last_played == START + 10 * MINUTE
