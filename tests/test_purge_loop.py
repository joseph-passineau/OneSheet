"""Tests for the history purge loop's errors, retries and current film."""

from __future__ import annotations

import asyncio
import logging
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from history_helpers import LIGHTHOUSE_ID, MINUTE, START, make_play
from idle_helpers import make_title
from runner_helpers import FakeClock
from web_helpers import FakeCatalog, fixed_clock, make_tracker, poster_url

from onesheet.database import open_database, open_memory_database
from onesheet.display_content import Timing
from onesheet.engine import Engine
from onesheet.history import History
from onesheet.now_playing import ManualPick
from onesheet.play_counter import Play, PlayCounter
from onesheet.titles import TitleKind
from onesheet.web import lifespan as web_lifespan
from onesheet.web.app import create_app
from onesheet.web.app_options import WebOptions
from onesheet.web.lifespan import _purge_history_loop, _run_checked
from onesheet.web.server import create_server

FIVE_SECONDS = 5.0
ONE_MINUTE_SECONDS = 60.0
HTTP_PORT = 8080
THREE_SLEEPS = 3
TWO_ATTEMPTS = 2
FAIL_ON_CALL = 2


class StopPurgeError(Exception):
    pass


def _long_play(minutes: int) -> Play:
    return make_play(
        "playing",
        tmdb_id=LIGHTHOUSE_ID,
        started_at=START,
        last_shown_at=START + minutes * MINUTE,
        counted=timedelta(minutes=minutes),
    )


def test_purge_loop_logs_busy_database_and_retries_a_minute_later(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    connection = open_memory_database()
    history = History(connection)
    attempts = 0

    def flaky_purge(now: datetime, playing: tuple[TitleKind, int] | None = None) -> None:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(history, "purge", flaky_purge)
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)
        if len(sleeps) == THREE_SLEEPS:
            raise StopPurgeError()

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)

    async def scenario() -> None:
        try:
            with pytest.raises(StopPurgeError):
                await _purge_history_loop(history, FakeClock(START), PlayCounter())
        finally:
            connection.close()

    with caplog.at_level(logging.WARNING):
        asyncio.run(scenario())
    assert sleeps == [ONE_MINUTE_SECONDS, ONE_MINUTE_SECONDS, ONE_MINUTE_SECONDS]
    assert attempts == TWO_ATTEMPTS
    assert "database is locked" in caplog.text


def test_purge_loop_keeps_a_long_film_removed_through_the_marker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    try:
        history = History(connection)
        history.save(_long_play(10))
        removed_at = START + 11 * MINUTE
        history.remove(TitleKind.MOVIE, LIGHTHOUSE_ID, removed_at)
        counter = PlayCounter(Timing())
        title = make_title(LIGHTHOUSE_ID, "The Last Lighthouse")
        counter.update(ManualPick(title=title, picked_at=START), START)
        assert counter.current_title == (TitleKind.MOVIE, LIGHTHOUSE_ID)
        clock = FakeClock(removed_at + 10 * MINUTE)
        sleeps: list[float] = []

        async def fake_sleep(seconds: float) -> None:
            sleeps.append(seconds)
            if len(sleeps) == TWO_ATTEMPTS:
                raise StopPurgeError()

        monkeypatch.setattr(asyncio, "sleep", fake_sleep)

        async def scenario() -> None:
            with pytest.raises(StopPurgeError):
                await _purge_history_loop(history, clock, counter)

        asyncio.run(scenario())
        history.save(_long_play(71))
        titles = history.titles()
    finally:
        connection.close()

    assert sleeps == [ONE_MINUTE_SECONDS, ONE_MINUTE_SECONDS]
    assert titles == []


def test_another_purge_error_is_logged_and_stops_the_service(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    original_purge = History.purge
    calls = 0

    def failing_purge(
        self: History, now: datetime, playing: tuple[TitleKind, int] | None = None
    ) -> None:
        nonlocal calls
        calls += 1
        if calls == FAIL_ON_CALL:
            raise RuntimeError("purge blew up")
        original_purge(self, now, playing)

    monkeypatch.setattr(History, "purge", failing_purge)
    monkeypatch.setattr(web_lifespan, "HISTORY_PURGE_INTERVAL_SECONDS", 0.01)

    async def scenario() -> int:
        port = 0
        options = WebOptions(port=HTTP_PORT, address_tracker=make_tracker()[0])
        app = create_app(Engine(), FakeCatalog(), fixed_clock(), poster_url, options)
        server = create_server(app, "127.0.0.1", port)
        async with asyncio.timeout(FIVE_SECONDS):
            await server.serve()
        return server.exit_code

    with caplog.at_level(logging.ERROR):
        exit_code = asyncio.run(scenario())
    assert exit_code == 1
    assert calls >= TWO_ATTEMPTS
    assert "The history purge failed" in caplog.text
    assert "purge blew up" in caplog.text


def test_run_checked_logs_its_message_and_reraises(caplog: pytest.LogCaptureFixture) -> None:
    async def failing() -> None:
        raise RuntimeError("task blew up")

    async def scenario() -> None:
        with pytest.raises(RuntimeError, match="task blew up"):
            await _run_checked("The custom task failed", failing())

    with caplog.at_level(logging.ERROR):
        asyncio.run(scenario())
    assert "The custom task failed" in caplog.text
    assert "task blew up" in caplog.text
