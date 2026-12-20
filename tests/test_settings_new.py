"""Tests for the screen, language, players and setup settings pages."""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path

import pytest
from pydantic import BaseModel, ValidationError

from onesheet.database import open_database
from onesheet.settings import (
    LanguageSettings,
    PlayersSettings,
    PosterLanguage,
    Rotation,
    ScreenSettings,
    SettingsStore,
    SetupSettings,
)


def _connection(tmp_path: Path) -> sqlite3.Connection:
    return open_database(tmp_path / "onesheet.db")


def test_new_pages_save_load_and_accept_every_value(tmp_path: Path) -> None:
    connection = _connection(tmp_path)
    try:
        store = SettingsStore(connection)
        for rotation in ("none", "right", "left", "half"):
            assert Rotation(rotation).value == rotation
            store.save_screen(ScreenSettings(rotation=Rotation(rotation)))
            assert SettingsStore(connection).settings.screen.rotation.value == rotation
        for posters in ("en-CA", "fr-CA"):
            assert PosterLanguage(posters).value == posters
            store.save_language(LanguageSettings.model_validate({"posters": posters}))
            assert SettingsStore(connection).settings.language.posters.value == posters
        for followed in (None, ["one"], ["one", "two"], [f"player-{i}" for i in range(100)]):
            players = PlayersSettings.model_validate({"followed": followed})
            store.save_players(players)
            assert list(SettingsStore(connection).settings.players.followed or []) == (
                followed or []
            )
        store.save_setup(SetupSettings(done=True))
        assert SettingsStore(connection).settings.setup.done is True
    finally:
        connection.close()


@pytest.mark.parametrize(
    "model,payload",
    [
        (ScreenSettings, {"rotation": "upside-down"}),
        (ScreenSettings, {"rotation": 90}),
        (LanguageSettings, {"posters": "en-US"}),
        (LanguageSettings, {"posters": "english"}),
        (PlayersSettings, {"followed": [f"player-{i}" for i in range(101)]}),
        (PlayersSettings, {"followed": ["one", "one"]}),
        (PlayersSettings, {"followed": "one"}),
        (PlayersSettings, {"followed": [1]}),
        (SetupSettings, {"done": "yes"}),
        (SetupSettings, {"done": 1}),
    ],
)
def test_refused_new_settings_values(model: type[BaseModel], payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        model.model_validate(payload)


def test_damaged_new_page_leaves_the_other_new_pages_intact(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    connection = _connection(tmp_path)
    try:
        store = SettingsStore(connection)
        screen = ScreenSettings(rotation=Rotation.LEFT)
        setup = SetupSettings(done=True)
        store.save_screen(screen)
        store.save_setup(setup)
        connection.execute(
            "INSERT INTO settings (page, value) VALUES (?, ?)", ("language", "{broken")
        )
        with caplog.at_level(logging.WARNING):
            loaded = store.settings
    finally:
        connection.close()

    assert loaded.screen == screen
    assert loaded.setup == setup
    assert loaded.language == LanguageSettings()
    assert loaded.players == PlayersSettings()
    assert "language settings could not be read" in caplog.text
    assert "screen settings could not be read" not in caplog.text
