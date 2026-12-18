"""Tests for saving and loading the settings pages."""

from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path

import pytest
from pydantic import ValidationError

from onesheet.database import open_database
from onesheet.settings import (
    IdleKind,
    IdleSettings,
    RatingLimit,
    SettingsStore,
)

DEFAULT_TIME_SECONDS = 60


def _connection(tmp_path: Path) -> sqlite3.Connection:
    return open_database(tmp_path / "onesheet.db")


def test_defaults_match_the_table(tmp_path: Path) -> None:
    connection = _connection(tmp_path)
    try:
        idle = SettingsStore(connection).settings.idle
    finally:
        connection.close()

    assert idle.kinds == (IdleKind.PREVIOUSLY_SHOWN, IdleKind.COMING_SOON)
    assert idle.rating_limit is RatingLimit.PG
    assert idle.time_per_poster_seconds == DEFAULT_TIME_SECONDS
    assert IdleKind.PREVIOUSLY_SHOWN.value == "previously-shown"
    assert IdleKind.COMING_SOON.value == "coming-soon"
    assert IdleKind.JUST_RELEASED.value == "just-released"
    assert RatingLimit.PG13.value == "PG-13"
    assert RatingLimit.ANY.value == "any"


def test_each_allowed_time_is_accepted() -> None:
    for seconds in (30, 60, 300, 900):
        idle = IdleSettings.model_validate({"time_per_poster_seconds": seconds})
        assert idle.time_per_poster_seconds == seconds


def test_each_allowed_rating_limit_is_accepted() -> None:
    for limit in ("G", "PG", "PG-13", "R", "any"):
        idle = IdleSettings.model_validate({"rating_limit": limit})
        assert idle.rating_limit.value == limit


def test_save_and_load_the_whole_idle_page_as_one_json_text(tmp_path: Path) -> None:
    connection = _connection(tmp_path)
    try:
        store = SettingsStore(connection)
        chosen = IdleSettings(
            kinds=(IdleKind.JUST_RELEASED, IdleKind.PREVIOUSLY_SHOWN),
            rating_limit=RatingLimit.R,
            time_per_poster_seconds=900,
        )
        store.save_idle(chosen)
        loaded = SettingsStore(connection).settings.idle
        rows = connection.execute("SELECT page, value FROM settings").fetchall()
    finally:
        connection.close()

    assert loaded == chosen
    assert len(rows) == 1
    assert rows[0][0] == "idle"
    assert json.loads(rows[0][1]) == {
        "kinds": ["just-released", "previously-shown"],
        "rating_limit": "R",
        "time_per_poster_seconds": 900,
    }


def test_saving_the_page_again_replaces_it(tmp_path: Path) -> None:
    connection = _connection(tmp_path)
    try:
        store = SettingsStore(connection)
        store.save_idle(IdleSettings(rating_limit=RatingLimit.G))
        store.save_idle(IdleSettings(kinds=(), rating_limit=RatingLimit.ANY))
        loaded = store.settings.idle
        count = connection.execute("SELECT COUNT(*) FROM settings").fetchone()[0]
    finally:
        connection.close()

    assert loaded.kinds == ()
    assert loaded.rating_limit is RatingLimit.ANY
    assert loaded.time_per_poster_seconds == DEFAULT_TIME_SECONDS
    assert count == 1


@pytest.mark.parametrize(
    "payload",
    [
        "not json",
        '{"kinds": ["not-a-kind"]}',
        '{"rating_limit": "NC-17"}',
        '{"time_per_poster_seconds": 120}',
        '{"kinds": ["coming-soon", "coming-soon"]}',
    ],
)
def test_an_unreadable_saved_page_gives_defaults_and_a_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, payload: str
) -> None:
    connection = _connection(tmp_path)
    connection.execute("INSERT INTO settings (page, value) VALUES (?, ?)", ("idle", payload))
    try:
        with caplog.at_level(logging.WARNING):
            idle = SettingsStore(connection).settings.idle
    finally:
        connection.close()

    assert idle == IdleSettings()
    assert "idle settings could not be read" in caplog.text


def test_invalid_values_are_refused_by_the_model() -> None:
    invalid = (
        {"time_per_poster_seconds": 120},
        {"kinds": ["unknown"]},
        {"kinds": ["coming-soon", "coming-soon"]},
        {"rating_limit": "NC-17"},
    )
    for payload in invalid:
        with pytest.raises(ValidationError):
            IdleSettings.model_validate(payload)


def test_settings_are_frozen() -> None:
    idle = IdleSettings()
    with pytest.raises(ValidationError):
        idle.rating_limit = RatingLimit.R
