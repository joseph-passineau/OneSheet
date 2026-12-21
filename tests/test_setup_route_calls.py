"""Tests for the engine and runner calls made by the setup routes."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from setup_api_helpers import MADE_UP_KEY, MutableClock, make_setup_app, open_pairing

from onesheet.engine import Engine
from onesheet.settings import SetupSettings
from onesheet.web import setup_routes

HTTP_NO_CONTENT = 204


def test_replacing_the_key_forgets_the_runners_pending_lookups(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(setup_routes, "check_token", lambda _token: None)
    app, _store = make_setup_app(tmp_path)
    app.state.settings_store.save_setup(SetupSettings(done=True))
    calls: list[str] = []
    runner = app.state.runner
    original = runner.forget_lookups

    def record() -> None:
        calls.append("forget")
        original()

    monkeypatch.setattr(runner, "forget_lookups", record)
    with TestClient(app) as client:
        response = client.put("/api/key", json={"key": MADE_UP_KEY})
    assert response.status_code == HTTP_NO_CONTENT
    assert calls == ["forget"]


def test_finishing_setup_restarts_the_first_minute_on_the_engine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = MutableClock()
    engine = Engine()
    app, store = make_setup_app(tmp_path, clock=clock, engine=engine)
    store.save(MADE_UP_KEY)
    calls: list[datetime] = []
    original = engine.restart_first_minute

    def record(now: datetime) -> None:
        calls.append(now)
        original(now)

    monkeypatch.setattr(engine, "restart_first_minute", record)
    with TestClient(app) as client:
        open_pairing(client, app)
        response = client.post("/api/setup/done")
    assert response.status_code == HTTP_NO_CONTENT
    assert calls == [clock.now]
