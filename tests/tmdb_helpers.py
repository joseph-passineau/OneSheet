"""Helpers for testing the TMDB catalog."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx

from onesheet.tmdb import BASE_URL, TmdbCatalog

TOKEN = "fake-read-access-token"
OK = 200
Handler = Callable[[httpx.Request], httpx.Response]


def make_catalog(
    handler: Handler, *, language: str = "en-CA", sleeps: list[float] | None = None
) -> TmdbCatalog:
    client = httpx.Client(
        base_url=BASE_URL,
        headers={"Authorization": f"Bearer {TOKEN}"},
        transport=httpx.MockTransport(handler),
    )
    sleep = sleeps.append if sleeps is not None else lambda _: None
    return TmdbCatalog(client, language, sleep=sleep)


def json_response(payload: dict[str, Any], status: int = OK) -> httpx.Response:
    return httpx.Response(status, json=payload)
