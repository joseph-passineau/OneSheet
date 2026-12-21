"""Tests for the real server: live streams, fast stop and failures."""

from __future__ import annotations

import asyncio
import json
import logging
import socket
import time
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
from engine_helpers import NIGHT_EXPRESS, T0
from runner_helpers import (
    BlockingCatalog,
    ExplodingCatalog,
    FakeClock,
    player_entries,
    preloaded_film_engine,
)
from web_app_helpers import mark_setup_done
from web_helpers import FakeCatalog, fixed_clock, make_tracker, poster_url

from onesheet.engine import Engine
from onesheet.web.address import AddressTracker
from onesheet.web.app import create_app
from onesheet.web.app_options import WebOptions
from onesheet.web.server import DEFAULT_PORT, GRACEFUL_SHUTDOWN_SECONDS, create_server

HTTP_OK = 200
HTTP_NO_CONTENT = 204
STOP_LIMIT_SECONDS = 2.0
BLOCKED_STOP_LIMIT_SECONDS = 3.0
WAIT_SECONDS = 5.0
EXPECTED_DEFAULT_PORT = 8080
PORT = 8080


def _free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = int(sock.getsockname()[1])
    sock.close()
    return port


async def _read_event(lines: AsyncIterator[str]) -> tuple[str | None, Any]:
    name: str | None = None
    data: list[str] = []
    async for line in lines:
        if line == "":
            if data:
                return name, json.loads("\n".join(data))
            name = None
            data = []
        elif line.startswith("event: "):
            name = line[len("event: ") :]
        elif line.startswith("data: "):
            data.append(line[len("data: ") :])
    raise AssertionError("live stream ended early")


async def _stream_change_and_stop(server: Any, base: str, serve_task: asyncio.Task[None]) -> float:
    async with (
        httpx.AsyncClient(timeout=WAIT_SECONDS) as client,
        client.stream("GET", f"{base}/events/display") as display,
        client.stream("GET", f"{base}/events/companion") as companion,
    ):
        assert display.status_code == HTTP_OK
        assert "text/event-stream" in display.headers["content-type"]
        assert companion.status_code == HTTP_OK
        display_lines = display.aiter_lines()
        companion_lines = companion.aiter_lines()
        first_name, first_data = await _read_event(display_lines)
        assert first_name == "content"
        assert first_data["poster"] is None
        companion_name, companion_data = await _read_event(companion_lines)
        assert companion_name == "content"
        assert companion_data["kind"] == "nothing"
        pick = await client.post(
            f"{base}/api/pick", json={"kind": "movie", "tmdb_id": NIGHT_EXPRESS.tmdb_id}
        )
        assert pick.status_code == HTTP_NO_CONTENT
        name, data = await _read_event(display_lines)
        assert name == "content"
        assert data["poster"]["url"] == "/posters/night-express.svg"
        companion_name, companion_data = await _read_event(companion_lines)
        assert companion_name == "content"
        assert companion_data["kind"] == "manual"
        started = time.monotonic()
        server.should_exit = True
        await asyncio.wait_for(serve_task, WAIT_SECONDS)
        return time.monotonic() - started


def test_real_server_streams_a_change_and_stops_in_under_two_seconds(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def scenario() -> float:
        port = _free_port()
        engine = Engine()
        catalog = FakeCatalog(title=NIGHT_EXPRESS)
        tracker, _finder = make_tracker()
        app = create_app(
            engine,
            catalog,
            fixed_clock(),
            poster_url,
            WebOptions(port=port, address_tracker=tracker),
        )
        mark_setup_done(app)
        server = create_server(app, "127.0.0.1", port)
        serve_task = asyncio.create_task(server.serve())
        await asyncio.wait_for(server.started_event.wait(), WAIT_SECONDS)
        return await _stream_change_and_stop(server, f"http://127.0.0.1:{port}", serve_task)

    with caplog.at_level(logging.ERROR):
        elapsed = asyncio.run(scenario())
    errors = [record for record in caplog.records if record.levelno >= logging.ERROR]
    assert elapsed < STOP_LIMIT_SECONDS
    assert errors == []


def test_real_server_stops_fast_while_a_lookup_is_blocked() -> None:
    async def scenario() -> float:
        port = _free_port()
        clock = FakeClock()
        engine = Engine()
        for entry in player_entries(T0, "00000000-0000-0000-0000-000000000002", "Blocked Film"):
            engine.handle(entry)
        catalog = BlockingCatalog(("Blocked Film",))
        tracker = AddressTracker(finder=lambda: "192.0.2.10")
        app = create_app(
            engine,
            catalog,
            clock,
            poster_url,
            WebOptions(port=port, address_tracker=tracker),
        )
        server = create_server(app, "127.0.0.1", port)
        serve_task = asyncio.create_task(server.serve())
        await asyncio.wait_for(server.started_event.wait(), WAIT_SECONDS)
        await asyncio.to_thread(catalog.one_started.wait, WAIT_SECONDS)
        started = time.monotonic()
        server.should_exit = True
        try:
            await asyncio.wait_for(serve_task, BLOCKED_STOP_LIMIT_SECONDS)
        finally:
            catalog.release_all()
        return time.monotonic() - started

    elapsed = asyncio.run(scenario())
    assert elapsed < BLOCKED_STOP_LIMIT_SECONDS


def test_server_turns_off_access_log_and_uses_a_two_second_grace() -> None:
    async def scenario() -> tuple[bool, int | None, bool]:
        app = create_app(
            Engine(),
            FakeCatalog(),
            fixed_clock(),
            poster_url,
            WebOptions(port=PORT, address_tracker=make_tracker()[0]),
        )
        server = create_server(app, "127.0.0.1", PORT)
        return (
            server.config.access_log,
            server.config.timeout_graceful_shutdown,
            server.config.proxy_headers,
        )

    access_log, timeout, proxy_headers = asyncio.run(scenario())
    assert access_log is False
    assert timeout == GRACEFUL_SHUTDOWN_SECONDS
    assert proxy_headers is False
    assert DEFAULT_PORT == EXPECTED_DEFAULT_PORT


def test_runner_failure_stops_the_server_with_exit_code_one(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def scenario() -> int:
        port = _free_port()
        clock = FakeClock()
        engine = Engine()
        preloaded_film_engine(engine, clock)
        for entry in player_entries(T0, "00000000-0000-0000-0000-000000000002", "Second Film"):
            engine.handle(entry)
        tracker = AddressTracker(finder=lambda: "192.0.2.10")
        app = create_app(
            engine,
            ExplodingCatalog(),
            clock,
            poster_url,
            WebOptions(port=port, address_tracker=tracker),
        )
        server = create_server(app, "127.0.0.1", port)
        serve_task = asyncio.create_task(server.serve())
        await asyncio.wait_for(serve_task, WAIT_SECONDS)
        return server.exit_code

    with caplog.at_level(logging.ERROR):
        exit_code = asyncio.run(scenario())
    assert exit_code == 1
    assert "The runner failed" in caplog.text
