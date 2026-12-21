"""Tests for the pairing API, its protection rules and its sessions."""

from __future__ import annotations

import logging
import sqlite3
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from setup_api_helpers import MADE_UP_KEY, MutableClock, make_setup_app
from web_app_helpers import make_service_app

from onesheet.pairing import PAIRING_REQUIRED_MESSAGE, SETUP_ALREADY_DONE_MESSAGE
from onesheet.pin import (
    PIN_REQUIRED_MESSAGE,
    TOO_MANY_TRIES_MESSAGE,
    WRONG_PIN_MESSAGE,
    hash_pin,
)
from onesheet.settings import SettingsStore
from onesheet.token_store import TokenStore
from onesheet.web.pin_routes import COOKIE_NAME

MADE_UP_NUMBER = "482915"
SPACED_NUMBER = "482 915"
MADE_UP_PIN = "7391"
WRONG_NUMBER = "000000"
WRONG_NUMBER_MESSAGE = "Wrong number. Look at the display."
HTTP_OK = 200
HTTP_NO_CONTENT = 204
HTTP_UNAUTHORIZED = 401
HTTP_FORBIDDEN = 403
HTTP_CONFLICT = 409
HTTP_TOO_MANY = 429
HTTP_BUSY = 503
TOKEN_BYTES = 32
MINUTE = 60


def _app(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    clock: MutableClock | None = None,
) -> tuple[FastAPI, TokenStore]:
    monkeypatch.setattr("onesheet.pairing.secrets.randbelow", lambda _limit: int(MADE_UP_NUMBER))
    return make_setup_app(tmp_path, clock=clock)


def test_the_right_number_opens_a_session_with_the_pin_cookie(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _store = _app(tmp_path, monkeypatch)
    with TestClient(app) as client:
        response = client.post("/api/pairing/open", json={"number": SPACED_NUMBER})
        cookie = response.headers["set-cookie"]
        token = response.cookies.get(COOKIE_NAME)
        settings = client.get("/api/settings")
    assert response.status_code == HTTP_NO_CONTENT
    assert token is not None
    assert len(bytes.fromhex(token)) == TOKEN_BYTES
    assert "HttpOnly" in cookie
    assert "samesite=strict" in cookie.lower()
    assert settings.status_code == HTTP_OK


@pytest.mark.parametrize(
    "payload",
    [
        {"number": WRONG_NUMBER},
        {"number": "482916"},
        {"number": "12345"},
        {"number": "12a456"},
        {"number": "٤٨٢٩١٥"},
        {"number": 482915},
        {"number": ["482915"]},
        {"number": None},
        {},
        None,
    ],
)
def test_a_wrong_number_or_anything_that_is_not_one_answers_403(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, payload: object
) -> None:
    app, _store = _app(tmp_path, monkeypatch)
    with TestClient(app) as client:
        client.cookies.clear()
        response = client.post("/api/pairing/open", json=payload)
        after = client.get("/api/settings")
    assert response.status_code == HTTP_FORBIDDEN
    assert response.json()["detail"] == WRONG_NUMBER_MESSAGE
    assert response.cookies.get(COOKIE_NAME) is None
    assert MADE_UP_NUMBER not in response.text
    assert after.status_code == HTTP_UNAUTHORIZED
    assert after.json() == {"detail": PAIRING_REQUIRED_MESSAGE, "reason": "pairing"}


def test_a_malformed_body_is_a_wrong_number(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _store = _app(tmp_path, monkeypatch)
    with TestClient(app) as client:
        response = client.post("/api/pairing/open", content="not json")
    assert response.status_code == HTTP_FORBIDDEN
    assert response.json()["detail"] == WRONG_NUMBER_MESSAGE


def test_the_fifth_wrong_number_and_the_minute_after(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = MutableClock()
    app, _store = _app(tmp_path, monkeypatch, clock)
    with TestClient(app) as client:
        for _ in range(4):
            wrong = client.post("/api/pairing/open", json={"number": WRONG_NUMBER})
            assert wrong.status_code == HTTP_FORBIDDEN
            assert wrong.json()["detail"] == WRONG_NUMBER_MESSAGE
        fifth = client.post("/api/pairing/open", json={"number": WRONG_NUMBER})
        assert fifth.status_code == HTTP_TOO_MANY
        assert fifth.json()["detail"] == TOO_MANY_TRIES_MESSAGE
        blocked = client.post("/api/pairing/open", json={"number": MADE_UP_NUMBER})
        assert blocked.status_code == HTTP_TOO_MANY
        clock.now += timedelta(seconds=MINUTE - 1)
        assert (
            client.post("/api/pairing/open", json={"number": MADE_UP_NUMBER}).status_code
            == HTTP_TOO_MANY
        )
        clock.now += timedelta(seconds=1)
        opened = client.post("/api/pairing/open", json={"number": MADE_UP_NUMBER})
    assert opened.status_code == HTTP_NO_CONTENT


def test_pairing_open_when_setup_is_done_answers_409(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, store = _app(tmp_path, monkeypatch)
    with TestClient(app) as client:
        opened = client.post("/api/pairing/open", json={"number": MADE_UP_NUMBER})
        store.save(MADE_UP_KEY)
        done = client.post("/api/setup/done")
        right = client.post("/api/pairing/open", json={"number": MADE_UP_NUMBER})
        wrong = client.post("/api/pairing/open", json={"number": WRONG_NUMBER})
    assert opened.status_code == HTTP_NO_CONTENT
    assert done.status_code == HTTP_NO_CONTENT
    for response in (right, wrong):
        assert response.status_code == HTTP_CONFLICT
        assert response.json()["detail"] == SETUP_ALREADY_DONE_MESSAGE
        assert response.cookies.get(COOKIE_NAME) is None


@pytest.mark.parametrize("saved_pin", [False, True])
def test_before_setup_protected_requests_ask_for_the_number(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, saved_pin: bool
) -> None:
    app, _store = _app(tmp_path, monkeypatch)
    if saved_pin:
        app.state.settings_store.save_pin(hash_pin(MADE_UP_PIN))
    with TestClient(app) as client:
        client.cookies.clear()
        missing = client.get("/api/settings")
        pin_try = None
        if saved_pin:
            pin_try = client.post("/api/pin/open", json={"pin": MADE_UP_PIN})
        opened = client.post("/api/pairing/open", json={"number": MADE_UP_NUMBER})
        allowed = client.get("/api/settings")
    assert missing.status_code == HTTP_UNAUTHORIZED
    assert missing.json() == {"detail": PAIRING_REQUIRED_MESSAGE, "reason": "pairing"}
    if saved_pin and pin_try is not None:
        assert pin_try.status_code == HTTP_FORBIDDEN
        assert pin_try.json()["detail"] == WRONG_PIN_MESSAGE
        assert pin_try.cookies.get(COOKIE_NAME) is None
    assert opened.status_code == HTTP_NO_CONTENT
    assert allowed.status_code == HTTP_OK


def test_after_setup_the_pin_reason_is_given_with_a_saved_pin(tmp_path: Path) -> None:
    app = make_service_app(tmp_path)
    with TestClient(app) as client:
        no_pin = client.get("/api/settings")
        client.put("/api/pin", json={"pin": MADE_UP_PIN})
        client.cookies.clear()
        with_pin = client.get("/api/settings")
        opened = client.post("/api/pin/open", json={"pin": MADE_UP_PIN})
        allowed = client.get("/api/settings")
    assert no_pin.status_code == HTTP_OK
    assert with_pin.status_code == HTTP_UNAUTHORIZED
    assert with_pin.json() == {"detail": PIN_REQUIRED_MESSAGE, "reason": "pin"}
    assert opened.status_code == HTTP_NO_CONTENT
    assert allowed.status_code == HTTP_OK


def test_a_busy_database_answers_try_again_during_setup_and_with_a_pin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    setup_folder = tmp_path / "setup"
    pin_folder = tmp_path / "pin"
    setup_folder.mkdir()
    pin_folder.mkdir()
    setup_app, _ = _app(setup_folder, monkeypatch)
    pin_app = make_service_app(pin_folder)

    def busy(_self: SettingsStore) -> None:
        raise sqlite3.OperationalError("database is locked")

    with TestClient(setup_app) as setup_client, TestClient(pin_app) as pin_client:
        pin_client.put("/api/pin", json={"pin": MADE_UP_PIN})
        pin_client.cookies.clear()
        monkeypatch.setattr(SettingsStore, "settings", property(busy))
        setup_response = setup_client.get("/api/settings")
        pairing_response = setup_client.post("/api/pairing/open", json={"number": MADE_UP_NUMBER})
        pin_response = pin_client.get("/api/settings")
    for response in (setup_response, pairing_response, pin_response):
        assert response.status_code == HTTP_BUSY
        assert response.json() == {"detail": "Try again in a moment."}


def test_finishing_setup_keeps_this_phones_session_and_others_need_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, store = _app(tmp_path, monkeypatch)
    with TestClient(app) as phone:
        paired = phone.post("/api/pairing/open", json={"number": MADE_UP_NUMBER})
        store.save(MADE_UP_KEY)
        done = phone.post("/api/setup/done")
        this_phone = phone.get("/api/settings")
        phone.cookies.clear()
        other = phone.get("/api/settings")
    assert paired.status_code == HTTP_NO_CONTENT
    assert done.status_code == HTTP_NO_CONTENT
    assert this_phone.status_code == HTTP_OK
    assert other.status_code == HTTP_OK


def test_finishing_setup_with_a_pin_keeps_this_phone_and_asks_others_for_the_pin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, store = _app(tmp_path, monkeypatch)
    with TestClient(app) as phone:
        paired = phone.post("/api/pairing/open", json={"number": MADE_UP_NUMBER})
        store.save(MADE_UP_KEY)
        assert phone.put("/api/pin", json={"pin": MADE_UP_PIN}).status_code == HTTP_NO_CONTENT
        assert phone.post("/api/setup/done").status_code == HTTP_NO_CONTENT
        this_phone = phone.get("/api/settings")
        phone.cookies.clear()
        refused = phone.get("/api/settings")
        opened = phone.post("/api/pin/open", json={"pin": MADE_UP_PIN})
        allowed = phone.get("/api/settings")
    assert paired.status_code == HTTP_NO_CONTENT
    assert this_phone.status_code == HTTP_OK
    assert refused.status_code == HTTP_UNAUTHORIZED
    assert refused.json() == {"detail": PIN_REQUIRED_MESSAGE, "reason": "pin"}
    assert opened.status_code == HTTP_NO_CONTENT
    assert allowed.status_code == HTTP_OK


def test_restart_during_setup_refuses_the_old_cookie_and_the_old_number(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    numbers = iter(["111111", "222222"])
    monkeypatch.setattr("onesheet.pairing.make_pairing_number", lambda: next(numbers))
    first_app = make_setup_app(tmp_path)[0]
    with TestClient(first_app) as first_phone:
        opened = first_phone.post("/api/pairing/open", json={"number": "111111"})
        assert opened.status_code == HTTP_NO_CONTENT
        old_token = opened.cookies.get(COOKIE_NAME)
        assert old_token is not None
    second_app = make_setup_app(tmp_path)[0]
    with TestClient(second_app) as second_phone:
        old_cookie = second_phone.get("/api/settings", cookies={COOKIE_NAME: old_token})
        old_number = second_phone.post("/api/pairing/open", json={"number": "111111"})
        new_number = second_phone.post("/api/pairing/open", json={"number": "222222"})
        allowed = second_phone.get("/api/settings")
    assert second_app.state.pairing.number == "222222"
    assert old_cookie.status_code == HTTP_UNAUTHORIZED
    assert old_cookie.json()["reason"] == "pairing"
    assert old_number.status_code == HTTP_FORBIDDEN
    assert new_number.status_code == HTTP_NO_CONTENT
    assert allowed.status_code == HTTP_OK


def test_the_number_never_appears_in_logs_after_a_right_and_a_wrong_try(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.DEBUG):
        app, _store = _app(tmp_path, monkeypatch)
        with TestClient(app) as client:
            wrong = client.post("/api/pairing/open", json={"number": WRONG_NUMBER})
            right = client.post("/api/pairing/open", json={"number": SPACED_NUMBER})
    assert wrong.status_code == HTTP_FORBIDDEN
    assert right.status_code == HTTP_NO_CONTENT
    for text in (wrong.text, right.text, caplog.text):
        assert MADE_UP_NUMBER not in text
        assert SPACED_NUMBER not in text
