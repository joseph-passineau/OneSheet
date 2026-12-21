"""Tests for the service's hooks, failures, purge and database lifetime."""

from __future__ import annotations

import asyncio
import logging
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path
from random import Random
from typing import Any

import httpx
import pytest
from engine_helpers import NIGHT_EXPRESS, T0
from fastapi import FastAPI
from fastapi.testclient import TestClient
from history_helpers import START, make_play
from runner_helpers import FakeClock, StaticCatalog
from web_app_helpers import free_port, make_service_app, mark_setup_done
from web_helpers import FakeCatalog, fixed_clock, make_tracker, poster_url

from onesheet.database import open_database, open_memory_database
from onesheet.display_content import DisplayState, Timing
from onesheet.engine import Engine, EngineState
from onesheet.history import History
from onesheet.play_counter import PlayCounter
from onesheet.runner import Runner, RunnerOptions
from onesheet.titles import Candidate, TitleKind
from onesheet.web.app import create_app
from onesheet.web.app_options import WebOptions
from onesheet.web.lifespan import _purge_history_loop
from onesheet.web.server import create_server

FIVE_SECONDS = 5.0
SIXTY_SECONDS = 60.0
HTTP_OK = 200
HTTP_NO_CONTENT = 204
PICK_ID = 11


class FailingReleaseCatalog(FakeCatalog):
    def released_between(self, first: date, last: date) -> list[Candidate]:
        raise RuntimeError("updater blew up")


def test_runner_passes_each_state_to_its_hook() -> None:
    async def scenario() -> EngineState:
        clock = FakeClock()
        seen: list[tuple[EngineState, datetime]] = []
        got = asyncio.Event()

        def on_state(state: EngineState, now: datetime) -> None:
            seen.append((state, now))
            got.set()

        runner = Runner(
            Engine(),
            StaticCatalog({}, {}),
            clock,
            RunnerOptions(on_state=on_state),
        )
        task = asyncio.create_task(runner.run())
        try:
            async with asyncio.timeout(FIVE_SECONDS):
                await got.wait()
        finally:
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        assert seen[0][1] is clock.now
        return seen[0][0]

    state = asyncio.run(scenario())
    assert state.content.state is DisplayState.NOTICE


def test_runner_hook_failure_is_logged_and_stops_the_runner(
    caplog: pytest.LogCaptureFixture,
) -> None:
    def on_state(_state: EngineState, _now: datetime) -> None:
        raise RuntimeError("hook failed")

    async def scenario() -> None:
        runner = Runner(
            Engine(),
            StaticCatalog({}, {}),
            FakeClock(),
            RunnerOptions(on_state=on_state),
        )
        async with asyncio.timeout(FIVE_SECONDS):
            await runner.run()

    with caplog.at_level(logging.ERROR), pytest.raises(RuntimeError, match="hook failed"):
        asyncio.run(scenario())
    assert "The runner failed" in caplog.text


def test_updater_failure_logs_and_stops_the_real_server_with_exit_code_one(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def scenario() -> int:
        port = free_port()
        tracker, _finder = make_tracker()
        app = create_app(
            Engine(),
            FailingReleaseCatalog(),
            fixed_clock(),
            poster_url,
            WebOptions(port=port, address_tracker=tracker),
        )
        server = create_server(app, "127.0.0.1", port)
        serve_task = asyncio.create_task(server.serve())
        try:
            async with asyncio.timeout(FIVE_SECONDS):
                await serve_task
        finally:
            if not serve_task.done():
                serve_task.cancel()
        return server.exit_code

    with caplog.at_level(logging.ERROR):
        exit_code = asyncio.run(scenario())
    assert exit_code == 1
    assert "The idle updater failed" in caplog.text


def test_database_is_closed_at_shutdown(tmp_path: Path) -> None:
    app = make_service_app(tmp_path)
    database: sqlite3.Connection = app.state.database
    with TestClient(app) as client:
        assert client.get("/api/settings").status_code == HTTP_OK
    with pytest.raises(sqlite3.ProgrammingError):
        database.execute("SELECT 1")


def test_history_is_purged_at_start(tmp_path: Path) -> None:
    path = tmp_path / "onesheet.db"
    connection = open_database(path)
    history = History(connection)
    history.save(make_play("hidden", last_shown_at=START))
    history.remove(history.titles()[0].kind, 10, START)
    connection.close()
    clock = FakeClock(START + timedelta(minutes=10))
    app = make_service_app(tmp_path, catalog=FakeCatalog(title=None), clock=clock)
    with TestClient(app) as client:
        assert client.get("/api/history").json()["lines"] == []
        assert app.state.history.restore(TitleKind.MOVIE, 10) is False


def test_purge_loop_waits_sixty_seconds(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    connection = open_memory_database()
    history = History(connection)
    waits: list[float] = []

    class StopPurgeError(Exception):
        pass

    async def fake_sleep(seconds: float) -> None:
        waits.append(seconds)
        raise StopPurgeError()

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)

    async def scenario() -> None:
        with pytest.raises(StopPurgeError):
            await _purge_history_loop(history, FakeClock(), PlayCounter())
        connection.close()

    asyncio.run(scenario())
    assert waits == [SIXTY_SECONDS]


def _first_server_app(path: Path, port: int) -> FastAPI:
    timing = Timing(
        first_minute=timedelta(0),
        play_minimum=timedelta(0),
        absence_limit=timedelta(0),
    )
    engine = Engine(timing=timing, random_source=Random(1))
    tracker, _finder = make_tracker()
    app = create_app(
        engine,
        FakeCatalog(title=NIGHT_EXPRESS),
        FakeClock(T0),
        poster_url,
        WebOptions(
            port=port,
            address_tracker=tracker,
            database_path=path,
            timing=timing,
        ),
    )
    mark_setup_done(app)
    return app


async def _run_first_server(path: Path, port: int) -> sqlite3.Connection:
    app = _first_server_app(path, port)
    server = create_server(app, "127.0.0.1", port)
    task = asyncio.create_task(server.serve())
    try:
        async with asyncio.timeout(FIVE_SECONDS):
            await server.started_event.wait()
        async with httpx.AsyncClient(
            base_url=f"http://127.0.0.1:{port}", timeout=FIVE_SECONDS
        ) as client:
            settings = await client.put(
                "/api/settings/idle",
                json={
                    "kinds": ["previously-shown", "just-released"],
                    "rating_limit": "PG-13",
                    "time_per_poster_seconds": 30,
                },
            )
            assert settings.status_code == HTTP_NO_CONTENT
            pick = await client.post("/api/pick", json={"kind": "movie", "tmdb_id": PICK_ID})
            assert pick.status_code == HTTP_NO_CONTENT
            async with asyncio.timeout(FIVE_SECONDS):
                while True:
                    lines = (await client.get("/api/history")).json()["lines"]
                    if lines and lines[0]["name"] == "Night Express":
                        break
                    await asyncio.sleep(0.05)
        server.should_exit = True
        async with asyncio.timeout(FIVE_SECONDS):
            await task
        database: sqlite3.Connection = app.state.database
        return database
    finally:
        if not task.done():
            task.cancel()


async def _run_second_server(path: Path, port: int) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    tracker, _finder = make_tracker()
    app = create_app(
        Engine(),
        FakeCatalog(title=NIGHT_EXPRESS),
        FakeClock(T0),
        poster_url,
        WebOptions(port=port, address_tracker=tracker, database_path=path),
    )
    server = create_server(app, "127.0.0.1", port)
    task = asyncio.create_task(server.serve())
    try:
        async with asyncio.timeout(FIVE_SECONDS):
            await server.started_event.wait()
        async with httpx.AsyncClient(
            base_url=f"http://127.0.0.1:{port}", timeout=FIVE_SECONDS
        ) as client:
            settings = (await client.get("/api/settings")).json()
            history = (await client.get("/api/history")).json()
        server.should_exit = True
        async with asyncio.timeout(FIVE_SECONDS):
            await task
        return settings, history["lines"]
    finally:
        if not task.done():
            task.cancel()


def test_real_server_keeps_history_and_settings_on_the_same_file(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = tmp_path / "onesheet.db"
    with caplog.at_level(logging.INFO):
        database = asyncio.run(_run_first_server(path, free_port()))
        with pytest.raises(sqlite3.ProgrammingError):
            database.execute("SELECT 1")
        settings, history = asyncio.run(_run_second_server(path, free_port()))
    pages = {page["page"]: page for page in settings["pages"]}
    assert "Saved play" in caplog.text
    assert "Fetched coming-soon list" in caplog.text
    assert "Settings changed" in caplog.text
    assert pages["idle"]["line"] == "Previously shown, just released \u00b7 up to PG-13"
    assert settings["values"]["idle"] == {
        "kinds": ["previously-shown", "just-released"],
        "rating_limit": "PG-13",
        "time_per_poster_seconds": 30,
    }
    assert [line["name"] for line in history] == ["Night Express"]
    assert history[0]["played"] == "Played December 20"
