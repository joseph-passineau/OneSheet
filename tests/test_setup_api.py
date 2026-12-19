"""Tests for the first setup API, key checking and safe answers."""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from web_app_helpers import free_port
from web_helpers import FakeCatalog, make_tracker

from onesheet.database import open_database
from onesheet.display_content import Timing
from onesheet.engine import Engine
from onesheet.runner import Clock
from onesheet.settings import IdleSettings, Settings, SettingsStore
from onesheet.tmdb import BAD_KEY_MESSAGE, KEY_REFUSED_MESSAGE, UNREACHABLE_MESSAGE
from onesheet.token_store import KEY_FROM_ENVIRONMENT_MESSAGE, TOKEN_ENV, TokenStore
from onesheet.web import setup_routes
from onesheet.web.app import WebOptions, create_app
from onesheet.web.server import create_server

MADE_UP_KEY = "made-up-key-for-setup"
MADE_UP_ENV_KEY = "made-up-environment-key"
HTTP_OK = 200
HTTP_NO_CONTENT = 204
HTTP_FORBIDDEN = 403
HTTP_CONFLICT = 409
HTTP_UNPROCESSABLE = 422
HTTP_BAD_GATEWAY = 502
FAST_ANSWER_SECONDS = 0.5
EVIL = {"Origin": "http://evil.example"}


class _MutableClock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 20, 19, 30, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


def _make_setup_app(
    tmp_path: Path,
    *,
    environment: dict[str, str] | None = None,
    clock: Clock | None = None,
    engine: Engine | None = None,
) -> tuple[FastAPI, TokenStore]:
    store = TokenStore(tmp_path / ".onesheet", environment or {})
    tracker, _finder = make_tracker()
    chosen_clock: Clock = (
        (lambda: datetime(2026, 12, 20, 19, 30, tzinfo=UTC)) if clock is None else clock
    )
    app = create_app(
        Engine() if engine is None else engine,
        FakeCatalog(title=None),
        chosen_clock,
        options=WebOptions(
            port=8080,
            address_tracker=tracker,
            database_path=tmp_path / ".onesheet" / "onesheet.db",
            token_store=store,
        ),
    )
    return app, store


def test_get_setup_returns_flags_and_each_step_value(tmp_path: Path) -> None:
    app, _store = _make_setup_app(tmp_path)
    with TestClient(app) as client:
        initial = client.get("/api/setup").json()
        screen = client.put("/api/settings/screen", json={"rotation": "half"})
        language = client.put("/api/settings/language", json={"posters": "fr-CA"})
        rating = client.put(
            "/api/settings/idle",
            json={
                "kinds": ["previously-shown"],
                "rating_limit": "R",
                "time_per_poster_seconds": 60,
            },
        )
        players = client.put("/api/settings/players", json={"followed": ["one", "two"]})
        assert screen.status_code == HTTP_NO_CONTENT
        assert language.status_code == HTTP_NO_CONTENT
        assert rating.status_code == HTTP_NO_CONTENT
        assert players.status_code == HTTP_NO_CONTENT
        after = client.get("/api/setup").json()
    assert initial == {
        "done": False,
        "has_key": False,
        "key_from_environment": False,
        "rotation": "none",
        "language": "en-CA",
        "rating_limit": "PG",
        "players": None,
    }
    assert after["rotation"] == "half"
    assert after["language"] == "fr-CA"
    assert after["rating_limit"] == "R"
    assert after["players"] == ["one", "two"]


def test_get_setup_reports_a_key_from_the_environment_without_showing_it(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    app, store = _make_setup_app(tmp_path, environment={TOKEN_ENV: MADE_UP_ENV_KEY})
    with caplog.at_level(logging.DEBUG), TestClient(app) as client:
        response = client.get("/api/setup")
        refused = client.put("/api/key", json={"key": MADE_UP_KEY})
    assert response.json()["has_key"] is True
    assert response.json()["key_from_environment"] is True
    assert refused.status_code == HTTP_CONFLICT
    assert refused.json()["detail"] == KEY_FROM_ENVIRONMENT_MESSAGE
    assert store.from_environment is True
    for text in (response.text, refused.text, caplog.text):
        assert MADE_UP_ENV_KEY not in text
        assert MADE_UP_KEY not in text


def test_put_key_saves_a_good_key_without_showing_it_in_the_answer_or_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(setup_routes, "check_token", lambda _token: None)
    app, store = _make_setup_app(tmp_path)
    with caplog.at_level(logging.DEBUG), TestClient(app) as client:
        response = client.put("/api/key", json={"key": f"  {MADE_UP_KEY}\n"})
        setup = client.get("/api/setup")
    assert response.status_code == HTTP_NO_CONTENT
    assert store.token == MADE_UP_KEY
    assert setup.json()["has_key"] is True
    for text in (response.text, setup.text, caplog.text):
        assert MADE_UP_KEY not in text


async def _ask_while_key_is_checked(
    app: FastAPI, started: threading.Event, release: threading.Event
) -> tuple[int, int, float]:
    port = free_port()
    server = create_server(app, "127.0.0.1", port)
    task = asyncio.create_task(server.serve())
    try:
        async with asyncio.timeout(5):
            await server.started_event.wait()
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}", timeout=5) as client:
            key_task = asyncio.create_task(client.put("/api/key", json={"key": MADE_UP_KEY}))
            assert await asyncio.to_thread(started.wait, 5)
            before = time.monotonic()
            other = await asyncio.wait_for(client.get("/api/setup"), timeout=1)
            elapsed = time.monotonic() - before
            release.set()
            key_response = await key_task
            return other.status_code, key_response.status_code, elapsed
    finally:
        release.set()
        server.should_exit = True
        async with asyncio.timeout(5):
            await task


def test_another_request_is_answered_while_the_key_is_checked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    started = threading.Event()
    release = threading.Event()

    def slow_check(_token: str) -> str | None:
        started.set()
        release.wait(5)
        return None

    monkeypatch.setattr(setup_routes, "check_token", slow_check)
    app, _store = _make_setup_app(tmp_path)
    other_status, key_status, elapsed = asyncio.run(
        _ask_while_key_is_checked(app, started, release)
    )
    assert other_status == HTTP_OK
    assert key_status == HTTP_NO_CONTENT
    assert elapsed < FAST_ANSWER_SECONDS


def test_put_key_answers_422_with_each_refused_sentence_and_never_repeats_the_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    app, store = _make_setup_app(tmp_path)
    with caplog.at_level(logging.DEBUG), TestClient(app) as client:
        for sentence in (KEY_REFUSED_MESSAGE, BAD_KEY_MESSAGE):
            monkeypatch.setattr(setup_routes, "check_token", lambda _token, s=sentence: s)
            response = client.put("/api/key", json={"key": MADE_UP_KEY})
            assert response.status_code == HTTP_UNPROCESSABLE
            assert response.json()["detail"] == sentence
            assert MADE_UP_KEY not in response.text
            assert MADE_UP_KEY not in caplog.text

        malformed = client.put("/api/key", content='{"key": ["' + MADE_UP_KEY + '"]}')
        attached = client.put("/api/key", json={"key": ["secret-" + MADE_UP_KEY]})
    assert malformed.status_code == HTTP_UNPROCESSABLE
    assert attached.status_code == HTTP_UNPROCESSABLE
    assert "secret-" not in attached.text
    assert MADE_UP_KEY not in malformed.text
    assert store.token is None


def test_put_key_answers_502_when_tmdb_cannot_be_reached(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(setup_routes, "check_token", lambda _token: UNREACHABLE_MESSAGE)
    app, _store = _make_setup_app(tmp_path)
    with TestClient(app) as client:
        response = client.put("/api/key", json={"key": MADE_UP_KEY})
    assert response.status_code == HTTP_BAD_GATEWAY
    assert response.json()["detail"] == UNREACHABLE_MESSAGE
    assert MADE_UP_KEY not in response.text


def test_setup_done_needs_a_key_and_never_goes_back(tmp_path: Path) -> None:
    app, store = _make_setup_app(tmp_path)
    with TestClient(app) as client:
        refused = client.post("/api/setup/done")
        assert refused.status_code == HTTP_CONFLICT
        assert refused.json()["detail"] == "Add your TMDB key first."
        assert client.get("/api/setup").json()["done"] is False

        store.save(MADE_UP_KEY)
        first = client.post("/api/setup/done")
        second = client.post("/api/setup/done")
        setup = client.get("/api/setup").json()
    assert first.status_code == HTTP_NO_CONTENT
    assert second.status_code == HTTP_NO_CONTENT
    assert setup["done"] is True


def test_setup_done_restarts_the_usual_first_minute(tmp_path: Path) -> None:
    clock = _MutableClock()
    engine = Engine(timing=Timing(first_minute=timedelta(minutes=1)))
    app, store = _make_setup_app(tmp_path, clock=clock, engine=engine)
    engine.set_idle([], Settings(idle=IdleSettings(kinds=())))
    with TestClient(app) as client:
        clock.now += timedelta(minutes=10)
        assert engine.state(clock.now).content.state.value == "dark"
        store.save(MADE_UP_KEY)
        assert client.post("/api/setup/done").status_code == HTTP_NO_CONTENT
        content = engine.state(clock.now).content
    assert content.state.value == "notice"
    assert content.notice is not None
    assert content.notice.heading == "What are you watching?"


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("PUT", "/api/key", {"key": MADE_UP_KEY}),
        ("POST", "/api/setup/done", None),
    ],
)
def test_other_sites_are_refused_on_each_new_request(
    tmp_path: Path, method: str, path: str, body: dict[str, str] | None
) -> None:
    app, store = _make_setup_app(tmp_path)
    store.save(MADE_UP_KEY)
    with TestClient(app) as client:
        response = client.request(method, path, json=body, headers=EVIL)
        setup = client.get("/api/setup")
        done = client.get("/api/setup").json()["done"]
    assert response.status_code == HTTP_FORBIDDEN
    assert setup.status_code == HTTP_OK
    assert done is False


def test_environment_key_is_not_saved_or_replaced(tmp_path: Path) -> None:
    app, store = _make_setup_app(tmp_path, environment={TOKEN_ENV: MADE_UP_ENV_KEY})
    with TestClient(app) as client:
        assert client.post("/api/setup/done").status_code == HTTP_NO_CONTENT
    assert store.token == MADE_UP_ENV_KEY
    assert not (tmp_path / ".onesheet" / "tmdb-token").exists()


def test_done_saved_in_the_database_stays_done_after_a_restart(tmp_path: Path) -> None:
    app, store = _make_setup_app(tmp_path)
    store.save(MADE_UP_KEY)
    with TestClient(app) as client:
        assert client.post("/api/setup/done").status_code == HTTP_NO_CONTENT
    connection = open_database(tmp_path / ".onesheet" / "onesheet.db")
    try:
        assert SettingsStore(connection).settings.setup.done is True
    finally:
        connection.close()
    with TestClient(_make_setup_app(tmp_path)[0]) as client:
        assert client.get("/api/setup").json()["done"] is True
