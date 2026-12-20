"""Tests for saving and loading the settings pages."""

from __future__ import annotations

import json
import logging
import sqlite3
from datetime import time
from pathlib import Path

import pytest
from pydantic import ValidationError

from onesheet.database import open_database
from onesheet.settings import (
    Dimming,
    IdleKind,
    IdleSettings,
    PlayingSettings,
    PosterLanguage,
    ProtectionSettings,
    RatingLimit,
    Rotation,
    SettingsStore,
)

DEFAULT_TIME_SECONDS = 60
DEFAULT_MINUTES_PER_POSTER = 10
DEFAULT_DARK_AFTER_MINUTES = 120


def _connection(tmp_path: Path) -> sqlite3.Connection:
    return open_database(tmp_path / "onesheet.db")


def test_defaults_match_the_table(tmp_path: Path) -> None:
    connection = _connection(tmp_path)
    try:
        settings = SettingsStore(connection).settings
    finally:
        connection.close()

    idle = settings.idle
    assert idle.kinds == (IdleKind.PREVIOUSLY_SHOWN, IdleKind.COMING_SOON)
    assert idle.rating_limit is RatingLimit.PG
    assert idle.time_per_poster_seconds == DEFAULT_TIME_SECONDS
    assert IdleKind.PREVIOUSLY_SHOWN.value == "previously-shown"
    assert IdleKind.COMING_SOON.value == "coming-soon"
    assert IdleKind.JUST_RELEASED.value == "just-released"
    assert RatingLimit.PG13.value == "PG-13"
    assert RatingLimit.ANY.value == "any"
    assert settings.playing.other_posters is True
    assert settings.playing.minutes_per_poster == DEFAULT_MINUTES_PER_POSTER
    assert settings.protection.shift is True
    assert settings.protection.dim is Dimming.PLAYING
    assert settings.protection.dark_after_minutes == DEFAULT_DARK_AFTER_MINUTES
    assert settings.protection.night is True
    assert settings.protection.night_from == time(23, 0)
    assert settings.protection.night_to == time(7, 0)
    assert settings.screen.rotation is Rotation.NONE
    assert settings.language.posters is PosterLanguage.ENGLISH
    assert settings.players.followed is None
    assert settings.setup.done is False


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


def test_each_playing_and_protection_value_is_accepted() -> None:
    for other_posters in (True, False):
        assert PlayingSettings(other_posters=other_posters).other_posters is other_posters
    for minutes in (5, 10, 20, 30):
        assert PlayingSettings(minutes_per_poster=minutes).minutes_per_poster == minutes
    for shift in (True, False):
        assert ProtectionSettings(shift=shift).shift is shift
    for dim in ("never", "playing", "always"):
        assert ProtectionSettings.model_validate({"dim": dim}).dim.value == dim
    for dark_minutes in (30, 120, 360, None):
        assert (
            ProtectionSettings.model_validate(
                {"dark_after_minutes": dark_minutes}
            ).dark_after_minutes
            == dark_minutes
        )
    for night in (True, False):
        assert ProtectionSettings(night=night).night is night
    hours = ProtectionSettings(
        night_from=time(22, 30),
        night_to=time(6, 15),
    )
    assert hours.night_from == time(22, 30)
    assert hours.night_to == time(6, 15)


@pytest.mark.parametrize(
    "payload",
    [
        {"other_posters": "yes"},
        {"other_posters": 1},
        {"minutes_per_poster": 15},
        {"minutes_per_poster": "10"},
    ],
)
def test_refused_playing_values(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        PlayingSettings.model_validate(payload)


@pytest.mark.parametrize(
    "payload",
    [
        {"shift": "yes"},
        {"shift": 0},
        {"dim": "sometimes"},
        {"dark_after_minutes": 60},
        {"dark_after_minutes": "never"},
        {"night": "no"},
        {"night_from": "25:00"},
        {"night_to": "not a time"},
        {"night_from": "23:00:30"},
        {"night_from": "23:00", "night_to": "23:00"},
        {"night_from": "07:00", "night_to": "07:00"},
        {"night_from": "23:00Z"},
        {"night_from": "23:00+02:00"},
        {"night_from": 3600},
        {"night_to": "07:00-05:00"},
    ],
)
def test_refused_protection_values(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ProtectionSettings.model_validate(payload)


def test_save_and_load_the_playing_and_protection_pages(tmp_path: Path) -> None:
    connection = _connection(tmp_path)
    try:
        store = SettingsStore(connection)
        playing = PlayingSettings(other_posters=False, minutes_per_poster=30)
        protection = ProtectionSettings(
            shift=False,
            dim=Dimming.ALWAYS,
            dark_after_minutes=None,
            night=False,
            night_from=time(22, 15),
            night_to=time(6, 30),
        )
        store.save_playing(playing)
        store.save_protection(protection)
        loaded = store.settings
        pages = {
            row[0]: json.loads(row[1])
            for row in connection.execute("SELECT page, value FROM settings").fetchall()
        }
    finally:
        connection.close()

    assert loaded.playing == playing
    assert loaded.protection == protection
    assert loaded.idle == IdleSettings()
    assert pages == {
        "playing": {"other_posters": False, "minutes_per_poster": 30},
        "protection": {
            "shift": False,
            "dim": "always",
            "dark_after_minutes": None,
            "night": False,
            "night_from": "22:15:00",
            "night_to": "06:30:00",
        },
    }


def test_one_damaged_page_does_not_affect_the_other_pages(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    connection = _connection(tmp_path)
    try:
        store = SettingsStore(connection)
        idle = IdleSettings(kinds=(IdleKind.JUST_RELEASED,), rating_limit=RatingLimit.R)
        protection = ProtectionSettings(shift=False, dim=Dimming.NEVER)
        store.save_idle(idle)
        store.save_protection(protection)
        connection.execute(
            "INSERT INTO settings (page, value) VALUES (?, ?)", ("playing", "{broken")
        )
        with caplog.at_level(logging.WARNING):
            loaded = store.settings
    finally:
        connection.close()

    assert loaded.idle == idle
    assert loaded.protection == protection
    assert loaded.playing == PlayingSettings()
    assert "playing settings could not be read" in caplog.text
    assert "idle settings could not be read" not in caplog.text
    assert "protection settings could not be read" not in caplog.text
