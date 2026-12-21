"""Tests for the PIN API, cookie sessions and safe answers."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from web_app_helpers import make_service_app

from onesheet.pin import (
    PIN_FORMAT_MESSAGE,
    PIN_REQUIRED_MESSAGE,
    TOO_MANY_TRIES_MESSAGE,
    WRONG_PIN_MESSAGE,
)
from onesheet.web.pin_routes import COOKIE_NAME

MADE_UP_PIN = "7391"
OTHER_PIN = "482605"
HTTP_NO_CONTENT = 204
HTTP_FORBIDDEN = 403
HTTP_UNAUTHORIZED = 401
HTTP_UNPROCESSABLE = 422
HTTP_TOO_MANY = 429
HTTP_OK = 200
GAP_SECONDS = 60
TOKEN_BYTES = 32


class _Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 20, 19, 30, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


def _open(client: TestClient, pin: str) -> Response:
    client.cookies.clear()
    return cast(Response, client.post("/api/pin/open", json={"pin": pin}))


def _token(response: Response) -> str:
    value = response.cookies.get(COOKIE_NAME)
    assert value is not None
    return value


def _request_with_cookie(client: TestClient, method: str, path: str, token: str) -> Response:
    client.cookies.clear()
    return cast(
        Response,
        client.request(method, path, cookies={COOKIE_NAME: token}),
    )


def _configured(tmp_path: Path) -> tuple[TestClient, _Clock]:
    clock = _Clock()
    app = make_service_app(tmp_path, clock=clock)
    client = TestClient(app)
    return client, clock


def test_put_pin_sets_replaces_and_removes_without_showing_the_pin(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    client, _clock = _configured(tmp_path)
    with caplog.at_level(logging.DEBUG), client:
        set_response = client.put("/api/pin", json={"pin": MADE_UP_PIN})
        first_token = _token(_open(client, MADE_UP_PIN))
        replace = client.put(
            "/api/pin",
            json={"pin": OTHER_PIN},
            cookies={COOKIE_NAME: first_token},
        )
        wrong = _open(client, MADE_UP_PIN)
        right = _open(client, OTHER_PIN)
        second_token = _token(right)
        remove = client.put(
            "/api/pin",
            json={"pin": None},
            cookies={COOKIE_NAME: second_token},
        )
        after_remove = client.get("/api/settings")
    assert set_response.status_code == HTTP_NO_CONTENT
    assert replace.status_code == HTTP_NO_CONTENT
    assert wrong.status_code == HTTP_FORBIDDEN
    assert right.status_code == HTTP_NO_CONTENT
    assert remove.status_code == HTTP_NO_CONTENT
    assert after_remove.status_code == HTTP_OK
    for text in (set_response.text, replace.text, wrong.text, right.text, remove.text):
        assert MADE_UP_PIN not in text
        assert OTHER_PIN not in text
    assert MADE_UP_PIN not in caplog.text
    assert OTHER_PIN not in caplog.text


@pytest.mark.parametrize(
    "payload",
    [
        {"pin": "123"},
        {"pin": "1234567"},
        {"pin": "12a4"},
        {"pin": "12 4"},
        {"pin": 1234},
        {"pin": ["7391"]},
        {},
        {"other": "7391"},
    ],
)
def test_put_pin_refuses_bad_values_without_repeating_them(
    tmp_path: Path, payload: dict[str, object]
) -> None:
    client, _clock = _configured(tmp_path)
    with client:
        response = client.put("/api/pin", json=payload)
    assert response.status_code == HTTP_UNPROCESSABLE
    assert response.json()["detail"] == PIN_FORMAT_MESSAGE
    assert MADE_UP_PIN not in response.text
    assert "12a4" not in response.text


def test_open_with_cookie_attributes_and_random_thirty_two_bytes(tmp_path: Path) -> None:
    client, _clock = _configured(tmp_path)
    with client:
        client.put("/api/pin", json={"pin": MADE_UP_PIN})
        first = _open(client, MADE_UP_PIN)
        second = _open(client, MADE_UP_PIN)
        cookie = first.headers["set-cookie"]
        token_a = _token(first)
        token_b = _token(second)
        settings = _request_with_cookie(client, "GET", "/api/settings", token_a)
    assert first.status_code == HTTP_NO_CONTENT
    assert second.status_code == HTTP_NO_CONTENT
    assert "HttpOnly" in cookie
    assert "samesite=strict" in cookie.lower()
    assert token_a != token_b
    assert len(bytes.fromhex(token_a)) == TOKEN_BYTES
    assert settings.status_code == HTTP_OK


def test_wrong_pin_and_the_fifth_try_and_its_minute(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    client, clock = _configured(tmp_path)
    with caplog.at_level(logging.DEBUG), client:
        client.put("/api/pin", json={"pin": MADE_UP_PIN})
        for _ in range(4):
            wrong = _open(client, "0000")
            assert wrong.status_code == HTTP_FORBIDDEN
            assert wrong.json()["detail"] == WRONG_PIN_MESSAGE
            assert MADE_UP_PIN not in wrong.text
        fifth = _open(client, "0000")
        assert fifth.status_code == HTTP_TOO_MANY
        assert fifth.json()["detail"] == TOO_MANY_TRIES_MESSAGE
        assert _open(client, MADE_UP_PIN).status_code == HTTP_TOO_MANY
        clock.now += timedelta(seconds=GAP_SECONDS - 1)
        assert _open(client, MADE_UP_PIN).status_code == HTTP_TOO_MANY
        clock.now += timedelta(seconds=1)
        opened = _open(client, MADE_UP_PIN)
        assert opened.status_code == HTTP_NO_CONTENT
    assert MADE_UP_PIN not in caplog.text


def test_a_bad_open_body_answers_wrong_pin_without_repeating_it(tmp_path: Path) -> None:
    client, _clock = _configured(tmp_path)
    with client:
        client.put("/api/pin", json={"pin": MADE_UP_PIN})
        missing = client.post("/api/pin/open", content="not json")
        wrong_shape = client.post("/api/pin/open", json={"pin": ["7391"]})
    assert missing.status_code == HTTP_FORBIDDEN
    assert wrong_shape.status_code == HTTP_FORBIDDEN
    assert wrong_shape.json()["detail"] == WRONG_PIN_MESSAGE
    assert MADE_UP_PIN not in wrong_shape.text


def test_a_session_expires_at_thirty_minutes_to_the_second(tmp_path: Path) -> None:
    client, clock = _configured(tmp_path)
    with client:
        client.put("/api/pin", json={"pin": MADE_UP_PIN})
        token = _token(_open(client, MADE_UP_PIN))
        clock.now += timedelta(minutes=29, seconds=59)
        assert _request_with_cookie(client, "GET", "/api/settings", token).status_code == HTTP_OK
        clock.now += timedelta(minutes=30)
        assert (
            _request_with_cookie(client, "GET", "/api/settings", token).status_code
            == HTTP_UNAUTHORIZED
        )


def test_a_jumping_clock_asks_for_the_pin_again(tmp_path: Path) -> None:
    client, clock = _configured(tmp_path)
    with client:
        client.put("/api/pin", json={"pin": MADE_UP_PIN})
        token = _token(_open(client, MADE_UP_PIN))
        clock.now -= timedelta(hours=1)
        assert (
            _request_with_cookie(client, "GET", "/api/settings", token).status_code
            == HTTP_UNAUTHORIZED
        )
        token = _token(_open(client, MADE_UP_PIN))
        assert _request_with_cookie(client, "GET", "/api/settings", token).status_code == HTTP_OK


def test_without_a_session_a_protected_request_answers_401_without_the_pin(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    client, _clock = _configured(tmp_path)
    with caplog.at_level(logging.DEBUG), client:
        client.put("/api/pin", json={"pin": MADE_UP_PIN})
        client.cookies.clear()
        response = client.get("/api/settings")
    assert response.status_code == HTTP_UNAUTHORIZED
    assert response.json() == {"detail": PIN_REQUIRED_MESSAGE, "reason": "pin"}
    assert MADE_UP_PIN not in response.text
    assert MADE_UP_PIN not in caplog.text


def test_setting_the_first_pin_opens_a_session_for_this_phone(tmp_path: Path) -> None:
    client, _clock = _configured(tmp_path)
    with client:
        response = client.put("/api/pin", json={"pin": MADE_UP_PIN})
        cookie = response.cookies.get(COOKIE_NAME)
        settings = client.get("/api/settings")
    assert response.status_code == HTTP_NO_CONTENT
    assert cookie is not None
    assert len(bytes.fromhex(cookie)) == TOKEN_BYTES
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "samesite=strict" in response.headers["set-cookie"].lower()
    assert settings.status_code == HTTP_OK
    assert MADE_UP_PIN not in response.text


def test_changing_the_pin_closes_every_other_session(tmp_path: Path) -> None:
    client, _clock = _configured(tmp_path)
    with client:
        client.put("/api/pin", json={"pin": MADE_UP_PIN})
        first = _token(_open(client, MADE_UP_PIN))
        second = _token(_open(client, MADE_UP_PIN))
        client.cookies.clear()
        changed = client.put(
            "/api/pin",
            json={"pin": OTHER_PIN},
            cookies={COOKIE_NAME: first},
        )
        kept = _request_with_cookie(client, "GET", "/api/settings", first)
        closed = _request_with_cookie(client, "GET", "/api/settings", second)
    assert changed.status_code == HTTP_NO_CONTENT
    assert kept.status_code == HTTP_OK
    assert closed.status_code == HTTP_UNAUTHORIZED
