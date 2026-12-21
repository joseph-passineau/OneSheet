"""Tests for serving stored posters, keeping them and offline idle posters."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import timedelta
from pathlib import Path
from random import Random

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from history_helpers import START
from poster_keeper_helpers import ImageServer, make_client
from runner_helpers import FakeClock
from web_app_helpers import free_port, mark_setup_done, seed_cached_history
from web_helpers import FakeCatalog, fixed_clock, make_tracker, poster_url

from onesheet.display_content import DisplayContent, DisplayState, Timing
from onesheet.engine import Engine
from onesheet.poster_keeper import PosterKeeper
from onesheet.web.app import create_app
from onesheet.web.app_options import WebOptions
from onesheet.web.server import create_server

HTTP_OK = 200
HTTP_NOT_FOUND = 404
HTTP_BAD_GATEWAY = 502
FIVE_SECONDS = 5.0
POLL_SECONDS = 0.02
PORT = 8080


def _make_app(
    tmp_path: Path,
    server: ImageServer,
    *,
    engine: Engine,
    catalog: FakeCatalog,
    clock: FakeClock,
) -> FastAPI:
    tracker, _finder = make_tracker()
    timing = Timing(first_minute=timedelta(0))
    app = create_app(
        engine,
        catalog,
        clock,
        poster_url,
        WebOptions(
            port=PORT,
            address_tracker=tracker,
            database_path=tmp_path / "onesheet.db",
            timing=timing,
            image_client=make_client(server),
        ),
    )
    mark_setup_done(app)
    return app


def _wait_for_idle(engine: Engine, clock: FakeClock) -> DisplayContent:
    deadline = time.monotonic() + FIVE_SECONDS
    content = engine.state(clock.now).content
    while content.state is not DisplayState.IDLE and time.monotonic() < deadline:
        time.sleep(POLL_SECONDS)
        content = engine.state(clock.now).content
    return content


def test_get_poster_downloads_saves_and_serves_it_once(tmp_path: Path) -> None:
    clock = FakeClock(START)
    server = ImageServer(clock)
    timing = Timing(first_minute=timedelta(0))
    engine = Engine(timing=timing, random_source=Random(1))
    app = _make_app(
        tmp_path,
        server,
        engine=engine,
        catalog=FakeCatalog(title=None),
        clock=clock,
    )
    with TestClient(app) as client:
        first = client.get("/posters/tmdb-poster.jpg")
        second = client.get("/posters/tmdb-poster.jpg")
    assert first.status_code == HTTP_OK
    assert first.content == b"tmdb-poster.jpg"
    assert first.headers["content-type"].startswith("image/jpeg")
    assert second.status_code == HTTP_OK
    assert [name for name, _when in server.calls] == ["tmdb-poster.jpg"]
    assert (tmp_path / "posters" / "tmdb-poster.jpg").read_bytes() == b"tmdb-poster.jpg"


@pytest.mark.parametrize(
    "name",
    ["a.svg", "..%2Fa.jpg", "a%2Fb.jpg", "a.exe", "a.jpg.tmp", "..%2Fa.png"],
)
def test_get_poster_refuses_bad_names_without_asking_the_server(tmp_path: Path, name: str) -> None:
    clock = FakeClock(START)
    server = ImageServer(clock)
    timing = Timing(first_minute=timedelta(0))
    app = _make_app(
        tmp_path,
        server,
        engine=Engine(timing=timing, random_source=Random(1)),
        catalog=FakeCatalog(title=None),
        clock=clock,
    )
    with TestClient(app) as client:
        response = client.get(f"/posters/{name}")
    assert response.status_code == HTTP_NOT_FOUND
    assert server.calls == []


def test_get_poster_answers_502_when_the_image_server_fails(tmp_path: Path) -> None:
    clock = FakeClock(START)
    server = ImageServer(clock)
    server.fail = True
    timing = Timing(first_minute=timedelta(0))
    app = _make_app(
        tmp_path,
        server,
        engine=Engine(timing=timing, random_source=Random(1)),
        catalog=FakeCatalog(title=None),
        clock=clock,
    )
    with TestClient(app) as client:
        response = client.get("/posters/failing.jpg")
    assert response.status_code == HTTP_BAD_GATEWAY
    assert not (tmp_path / "posters" / "failing.jpg").exists()


def test_a_stored_poster_is_served_without_the_image_server(tmp_path: Path) -> None:
    title = seed_cached_history(tmp_path)
    clock = FakeClock(START)
    server = ImageServer(clock)
    server.fail = True
    timing = Timing(first_minute=timedelta(0))
    app = _make_app(
        tmp_path,
        server,
        engine=Engine(timing=timing, random_source=Random(1)),
        catalog=FakeCatalog(title=title),
        clock=clock,
    )
    with TestClient(app) as client:
        response = client.get("/posters/lighthouse.jpg")
    assert response.status_code == HTTP_OK
    assert response.content == b"lighthouse"
    assert server.calls == []


def test_an_idle_poster_waits_for_its_image_and_joins_when_it_arrives(
    tmp_path: Path,
) -> None:
    title = seed_cached_history(tmp_path)
    (tmp_path / "posters" / "lighthouse.jpg").unlink()
    clock = FakeClock(START)
    server = ImageServer(clock)
    server.block = True
    timing = Timing(first_minute=timedelta(0))
    engine = Engine(timing=timing, random_source=Random(1))
    app = _make_app(
        tmp_path,
        server,
        engine=engine,
        catalog=FakeCatalog(title=title),
        clock=clock,
    )
    with TestClient(app):
        assert server.started.wait(FIVE_SECONDS)
        before = engine.state(clock.now).content
        assert before.state is DisplayState.NOTICE
        assert before.marquee == "Welcome"
        server.release.set()
        after = _wait_for_idle(engine, clock)
    assert after.state is DisplayState.IDLE
    assert after.poster is not None
    assert after.poster.title == "The Last Lighthouse"


def test_a_stored_idle_poster_survives_a_restart_with_the_image_server_down(
    tmp_path: Path,
) -> None:
    title = seed_cached_history(tmp_path)
    (tmp_path / "posters" / "lighthouse.jpg").unlink()
    timing = Timing(first_minute=timedelta(0))
    clock = FakeClock(START)
    online = ImageServer(clock)
    engine = Engine(timing=timing, random_source=Random(1))
    app = _make_app(
        tmp_path,
        online,
        engine=engine,
        catalog=FakeCatalog(title=title),
        clock=clock,
    )
    with TestClient(app) as client:
        arrived = _wait_for_idle(engine, clock)
        assert arrived.state is DisplayState.IDLE
        assert client.get("/posters/lighthouse.jpg").content == b"lighthouse.jpg"

    offline = ImageServer(clock)
    offline.fail = True
    clock_two = FakeClock(START)
    engine_two = Engine(timing=timing, random_source=Random(1))
    app_two = _make_app(
        tmp_path,
        offline,
        engine=engine_two,
        catalog=FakeCatalog(title=title),
        clock=clock_two,
    )
    with TestClient(app_two) as client:
        still_there = engine_two.state(clock_two.now).content
        image = client.get("/posters/lighthouse.jpg")
    assert still_there.state is DisplayState.IDLE
    assert still_there.poster is not None
    assert still_there.poster.title == "The Last Lighthouse"
    assert image.status_code == HTTP_OK
    assert image.content == b"lighthouse.jpg"
    assert offline.calls == []


def test_poster_keeper_failure_stops_the_real_server_with_exit_code_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    async def exploding_run(_self: PosterKeeper) -> None:
        raise RuntimeError("keeper blew up")

    monkeypatch.setattr(PosterKeeper, "run", exploding_run)

    async def scenario() -> int:
        port = free_port()
        tracker, _finder = make_tracker()
        app = create_app(
            Engine(),
            FakeCatalog(title=None),
            fixed_clock(),
            poster_url,
            WebOptions(port=port, address_tracker=tracker),
        )
        server = create_server(app, "127.0.0.1", port)
        task = asyncio.create_task(server.serve())
        try:
            async with asyncio.timeout(FIVE_SECONDS):
                await task
        finally:
            if not task.done():
                task.cancel()
        return server.exit_code

    with caplog.at_level(logging.ERROR):
        exit_code = asyncio.run(scenario())
    assert exit_code == 1
    assert "The poster keeper failed" in caplog.text
    assert "keeper blew up" in caplog.text
