"""Tests that checking and installing updates need the PIN session."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from web_app_helpers import setup_done_database
from web_helpers import FakeCatalog, fixed_clock

from onesheet.engine import Engine
from onesheet.web.app import create_app
from onesheet.web.app_options import WebOptions

MADE_UP_PIN = "7391"
MADE_UP_VERSION = "1.0.0"
HTTP_OK = 200
HTTP_NO_CONTENT = 204
HTTP_UNAUTHORIZED = 401


def _app(tmp_path: Path) -> tuple[FastAPI, list[bool]]:
    database_path = setup_done_database(tmp_path / ".onesheet")
    started: list[bool] = []
    options = WebOptions(
        port=8080,
        database_path=database_path,
        package_version=MADE_UP_VERSION,
        updates_installed=True,
        start_update=lambda: started.append(True),
    )
    app = create_app(Engine(), FakeCatalog(), fixed_clock(), options=options)
    return app, started


def test_with_a_pin_updates_need_a_session_and_install_does_not_start_the_updater(
    tmp_path: Path,
) -> None:
    app, started = _app(tmp_path)
    with TestClient(app) as client:
        client.put("/api/pin", json={"pin": MADE_UP_PIN})
        client.cookies.clear()
        state = client.get("/api/updates")
        check = client.post("/api/updates/check")
        install = client.post("/api/updates/install")
    assert state.status_code == HTTP_OK
    assert check.status_code == HTTP_UNAUTHORIZED
    assert install.status_code == HTTP_UNAUTHORIZED
    assert started == []


def test_with_a_pin_session_install_starts_the_updater(tmp_path: Path) -> None:
    app, started = _app(tmp_path)
    with TestClient(app) as client:
        client.put("/api/pin", json={"pin": MADE_UP_PIN})
        client.cookies.clear()
        opened = client.post("/api/pin/open", json={"pin": MADE_UP_PIN})
        response = client.post("/api/updates/install")
    assert opened.status_code == HTTP_NO_CONTENT
    assert response.status_code == HTTP_NO_CONTENT
    assert started == [True]
