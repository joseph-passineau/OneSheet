"""Tests that saving a play survives a busy database."""

from __future__ import annotations

import logging
import sqlite3
from datetime import timedelta

import pytest
from idle_helpers import START, make_title
from runner_helpers import FakeClock

from onesheet.database import open_memory_database
from onesheet.display_content import Timing
from onesheet.engine import Engine
from onesheet.history import History
from onesheet.play_counter import Play, PlayCounter
from onesheet.settings import SettingsStore
from onesheet.web.settings_routes import IdleService

PLAY_MINIMUM = timedelta(seconds=1)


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
