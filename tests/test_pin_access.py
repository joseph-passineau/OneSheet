"""Tests for the PIN route groups, open routes, setup and --remove-pin."""

from __future__ import annotations

import io
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from web_app_helpers import make_service_app, setup_done_database
from web_helpers import FakeCatalog

from onesheet import __main__ as live
from onesheet.database import open_database
from onesheet.engine import Engine
from onesheet.pairing import PAIRING_REQUIRED_MESSAGE
from onesheet.pin import PinService, hash_pin
from onesheet.settings import SettingsStore
from onesheet.web.app import create_app
from onesheet.web.app_options import WebOptions
from onesheet.web.pin_routes import COOKIE_NAME, OPEN_API_ROUTES, PROTECTED_API_ROUTES

MADE_UP_PIN = "7391"
HTTP_NO_CONTENT = 204
HTTP_UNAUTHORIZED = 401
HTTP_FORBIDDEN = 403
HTTP_OK = 200


def _route_pairs(app: FastAPI) -> set[str]:
    pairs: set[str] = set()
    for route in app.routes:
        if not isinstance(route, APIRoute) or not route.path.startswith("/api/"):
            continue
        for method in route.methods or set():
            pairs.add(f"{method} {route.path}")
    return pairs


def _fixed_clock() -> datetime:
    return datetime(2026, 12, 20, 19, 30, tzinfo=UTC)


def _live_folder_app(tmp_path: Path) -> FastAPI:
    database_path = setup_done_database(tmp_path / ".onesheet")
    return create_app(
        Engine(),
        FakeCatalog(),
        _fixed_clock,
        options=WebOptions(port=8080, database_path=database_path),
    )


def test_every_api_route_is_in_exactly_one_of_the_two_groups(tmp_path: Path) -> None:
    app = make_service_app(tmp_path)
    pairs = _route_pairs(app)
    assert pairs
    assert OPEN_API_ROUTES.isdisjoint(PROTECTED_API_ROUTES)
    missing = pairs - OPEN_API_ROUTES - PROTECTED_API_ROUTES
    assert missing == set()
    assert pairs == OPEN_API_ROUTES | PROTECTED_API_ROUTES


def test_every_protected_route_answers_401_without_a_session(tmp_path: Path) -> None:
    app = make_service_app(tmp_path)
    with TestClient(app) as client:
        client.put("/api/pin", json={"pin": MADE_UP_PIN})
        for pair in sorted(PROTECTED_API_ROUTES):
            method, path = pair.split(" ", 1)
            client.cookies.clear()
            response = client.request(method, path)
            assert response.status_code == HTTP_UNAUTHORIZED, pair
            assert MADE_UP_PIN not in response.text


def test_every_open_route_and_the_pages_stay_open_with_a_pin(tmp_path: Path) -> None:
    app = make_service_app(tmp_path)
    with TestClient(app) as client:
        client.put("/api/pin", json={"pin": MADE_UP_PIN})
        client.cookies.clear()
        calls = [
            ("GET", "/"),
            ("GET", "/display"),
            ("GET", "/posters/a.exe"),
            ("GET", "/api/search?name="),
            ("POST", "/api/pick"),
            ("POST", "/api/pick/pause"),
            ("POST", "/api/pick/resume"),
            ("POST", "/api/pick/end"),
            ("POST", "/api/light-up"),
            ("POST", "/api/pairing/open"),
        ]
        for method, path in calls:
            response = client.request(method, path)
            assert response.status_code != HTTP_UNAUTHORIZED, (method, path)
        assert (
            client.post("/api/pick", json={"kind": "movie", "tmdb_id": 11}).status_code
            == HTTP_NO_CONTENT
        )


def test_during_setup_a_saved_pin_opens_nothing_and_the_number_does(tmp_path: Path) -> None:
    folder = tmp_path / ".onesheet"
    connection = open_database(folder / "onesheet.db")
    try:
        SettingsStore(connection).save_pin(hash_pin(MADE_UP_PIN))
    finally:
        connection.close()
    app = create_app(
        Engine(),
        FakeCatalog(),
        _fixed_clock,
        options=WebOptions(port=8080, database_path=folder / "onesheet.db"),
    )
    with TestClient(app) as client:
        client.cookies.clear()
        pin_open = client.post("/api/pin/open", json={"pin": MADE_UP_PIN})
        refused = client.get("/api/settings")
        client.cookies.clear()
        opened = client.post("/api/pairing/open", json={"number": app.state.pairing.number})
        response = client.get("/api/settings")
    assert pin_open.status_code == HTTP_FORBIDDEN
    assert pin_open.cookies.get(COOKIE_NAME) is None
    assert refused.status_code == HTTP_UNAUTHORIZED
    assert refused.json() == {
        "detail": PAIRING_REQUIRED_MESSAGE,
        "reason": "pairing",
    }
    assert opened.status_code == HTTP_NO_CONTENT
    assert response.status_code == HTTP_OK


def test_remove_pin_works_while_the_service_is_running(tmp_path: Path) -> None:
    app = _live_folder_app(tmp_path)
    with TestClient(app) as client:
        assert client.put("/api/pin", json={"pin": MADE_UP_PIN}).status_code == HTTP_NO_CONTENT
        client.cookies.clear()
        assert client.get("/api/settings").status_code == HTTP_UNAUTHORIZED
        output = io.StringIO()
        code = live.main(["--remove-pin"], stdout=output, home=tmp_path)
        assert code == 0
        assert output.getvalue().strip() == live.PIN_REMOVED_MESSAGE
        assert client.get("/api/settings").status_code == HTTP_OK
    connection = open_database(tmp_path / ".onesheet" / "onesheet.db")
    try:
        assert SettingsStore(connection).load_pin() is None
    finally:
        connection.close()


def test_remove_pin_does_not_need_a_network_or_key(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def fail(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("must not check the network or key")

    monkeypatch.setattr(live, "find_network_address", fail)
    output = io.StringIO()
    code = live.main(["--remove-pin"], env={}, stdout=output, home=tmp_path)
    assert code == 0
    assert output.getvalue().strip() == live.PIN_REMOVED_MESSAGE


def test_a_service_pin_object_survives_not_being_set(tmp_path: Path) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    try:
        service = PinService(SettingsStore(connection), _fixed_clock)
        assert service.is_set() is False
        assert service.is_open(None, _fixed_clock()) is False
    finally:
        connection.close()
