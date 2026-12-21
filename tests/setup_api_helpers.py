"""Shared helpers for the setup and key API tests."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx
from fastapi import FastAPI
from web_helpers import FakeCatalog, make_tracker

from onesheet.engine import Engine
from onesheet.runner import Clock
from onesheet.token_store import TokenStore
from onesheet.web.app import create_app
from onesheet.web.app_options import WebOptions
from onesheet.web.pin_routes import COOKIE_NAME

MADE_UP_KEY = "made-up-key-for-setup"
MADE_UP_ENV_KEY = "made-up-environment-key"


class MutableClock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 20, 19, 30, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


def make_setup_app(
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


def open_pairing(client: httpx.Client | httpx.AsyncClient, app: FastAPI) -> None:
    """Give a test client an open pairing session, as the display's number would."""
    pairing = app.state.pairing
    result = pairing.open(pairing.number, pairing.now())
    assert result.token is not None
    client.cookies.set(COOKIE_NAME, result.token)
