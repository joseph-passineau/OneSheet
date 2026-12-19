"""Tests that saving a play survives a busy database."""

from __future__ import annotations

import logging
import sqlite3
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from idle_helpers import START, make_title
from runner_helpers import FakeClock
from web_app_helpers import make_service_app
from web_helpers import fake_poster_url

from onesheet.database import open_memory_database
from onesheet.display_content import Timing
from onesheet.engine import Engine
from onesheet.history import History
from onesheet.play_counter import Play, PlayCounter
from onesheet.settings import (
    Rotation,
    ScreenSettings,
    Settings,
    SettingsStore,
    SetupSettings,
)
from onesheet.web.address import AddressTracker
from onesheet.web.idle_service import IdleService
from onesheet.web.setup_routes import CompanionPresence
from onesheet.web.view_builder import ViewParts, make_view_builder

PLAY_MINIMUM = timedelta(seconds=1)
HTTP_NO_CONTENT = 204
HTTP_BUSY = 503


def _busy_settings(_self: SettingsStore) -> Settings:
    raise sqlite3.OperationalError("database is locked")


def test_views_keep_the_last_settings_when_the_database_is_busy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection = open_memory_database()
    try:
        store = SettingsStore(connection)
        store.save_setup(SetupSettings(done=True))
        store.save_screen(ScreenSettings(rotation=Rotation.RIGHT))
        clock = FakeClock(START)
        builder = make_view_builder(
            ViewParts(
                display_poster_url=fake_poster_url,
                companion_poster_url=fake_poster_url,
                tracker=AddressTracker(finder=lambda: "192.0.2.10"),
                port=8080,
                settings_store=store,
                presence=CompanionPresence(clock),
            )
        )
        title = make_title(10, "Film", certification="PG", poster="/film.jpg")
        engine = Engine()
        engine.pick(title, START)
        state = engine.state(START)
        before, _view = builder(state, START)
        monkeypatch.setattr(SettingsStore, "settings", property(_busy_settings))
        after, _view = builder(state, START)
    finally:
        connection.close()
    assert before.rotation is Rotation.RIGHT
    assert after.rotation is Rotation.RIGHT
    assert after.poster is not None
    assert after.notice is None


def test_a_busy_database_refuses_a_protected_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = make_service_app(tmp_path)
    with TestClient(app) as client:
        assert client.put("/api/pin", json={"pin": "7391"}).status_code == HTTP_NO_CONTENT
        client.cookies.clear()
        monkeypatch.setattr(SettingsStore, "settings", property(_busy_settings))
        response = client.get("/api/diagnostics/players")
    assert response.status_code == HTTP_BUSY
    assert response.json()["detail"] == "Try again in a moment."


def test_saving_a_play_survives_a_busy_database_and_retries_later(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    connection = open_memory_database()
    try:
        history = History(connection)
        engine = Engine(timing=Timing(first_minute=timedelta(0), play_minimum=PLAY_MINIMUM))
        title = make_title(10, "Film", certification="PG")
        engine.pick(title, START)
        service = IdleService(engine, history, SettingsStore(connection), FakeClock(START))
        service.play_counter = PlayCounter(
            Timing(first_minute=timedelta(0), play_minimum=PLAY_MINIMUM)
        )
        original_save = history.save
        calls: list[Play] = []

        def busy_save(play: Play) -> None:
            calls.append(play)
            if len(calls) == 1:
                raise sqlite3.OperationalError("database is locked")
            original_save(play)

        monkeypatch.setattr(history, "save", busy_save)
        state = engine.state(START)
        service.on_state(state, START)
        later = START + PLAY_MINIMUM
        state = engine.state(later)
        with caplog.at_level(logging.WARNING):
            service.on_state(state, later)
        assert history.titles() == []
        assert "database is locked" in caplog.text
        service.on_state(state, later)
        assert len(history.titles()) == 1
    finally:
        connection.close()
