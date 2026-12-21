"""Tests for safe key checking and log redaction in the setup API."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from setup_api_helpers import MADE_UP_KEY, make_setup_app, open_pairing

from onesheet.log_files import configure_logging
from onesheet.tmdb import BAD_KEY_MESSAGE, check_token
from onesheet.web import setup_routes

HTTP_NO_CONTENT = 204
HTTP_UNPROCESSABLE = 422
SHORT_CODE = "0123456789abcdef" * 2
MESSAGE = "The player Television is here"
DAMAGED_KEY = "made-up-key with spaces"


def _flush_onesheet_logs() -> None:
    for handler in logging.getLogger().handlers:
        if getattr(handler, "_onesheet_log_handler", False):
            handler.flush()


def _remove_onesheet_logs() -> None:
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, "_onesheet_log_handler", False):
            root.removeHandler(handler)
            handler.close()


def test_a_short_refused_key_does_not_hide_its_letters_from_later_logs(
    tmp_path: Path,
) -> None:
    app, store = make_setup_app(tmp_path)
    path = configure_logging(tmp_path, None)
    try:
        with TestClient(app) as client:
            open_pairing(client, app)
            short = client.put("/api/key", json={"key": "e"})
            refused = client.put("/api/key", json={"key": DAMAGED_KEY})
        logging.getLogger("onesheet.test").info(MESSAGE)
        _flush_onesheet_logs()
        text = path.read_text(encoding="utf-8")
    finally:
        _remove_onesheet_logs()
    assert short.status_code == HTTP_UNPROCESSABLE
    assert short.json()["detail"] == BAD_KEY_MESSAGE
    assert refused.status_code == HTTP_UNPROCESSABLE
    assert MESSAGE in text
    assert DAMAGED_KEY not in text
    assert store.token is None


def test_only_a_well_formed_key_is_hidden_before_checking(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hidden: list[str] = []
    checked: list[tuple[str, list[str]]] = []
    app, store = make_setup_app(tmp_path)

    def remember(token: str) -> None:
        hidden.append(token)

    def check(token: str) -> str | None:
        checked.append((token.strip(), list(hidden)))
        if token.strip() == MADE_UP_KEY:
            return None
        return check_token(token)

    monkeypatch.setattr(setup_routes, "hide_from_logs", remember)
    monkeypatch.setattr(setup_routes, "check_token", check)
    with TestClient(app) as client:
        open_pairing(client, app)
        short = client.put("/api/key", json={"key": "e"})
        code = client.put("/api/key", json={"key": SHORT_CODE})
        accepted = client.put("/api/key", json={"key": f"  {MADE_UP_KEY}\n"})
    assert short.status_code == HTTP_UNPROCESSABLE
    assert code.status_code == HTTP_UNPROCESSABLE
    assert accepted.status_code == HTTP_NO_CONTENT
    assert store.token == MADE_UP_KEY
    assert hidden == [MADE_UP_KEY]
    assert (MADE_UP_KEY, [MADE_UP_KEY]) in checked
