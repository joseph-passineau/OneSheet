"""Poster addresses and offline clients for the simulator."""

from __future__ import annotations

import httpx

from onesheet.tmdb import poster_url as tmdb_poster_url
from onesheet.web.app import service_poster_url

POSTER_PREFIX = "/simulator/posters"


def simulator_poster_url(path: str, _size: str) -> str:
    """Serve a mockup poster from the simulator's own copy."""
    return f"{POSTER_PREFIX}{path}"


def simulator_real_poster_url(path: str, size: str) -> str:
    """Serve made-up posters locally and TMDB posters from TMDB."""
    if path.lower().endswith(".svg"):
        return simulator_poster_url(path, size)
    return tmdb_poster_url(path, size)


def simulator_display_poster_url(path: str, size: str) -> str:
    """Serve made-up display posters locally and real ones from the service."""
    if path.lower().endswith(".svg"):
        return simulator_poster_url(path, size)
    return service_poster_url(path, size)


def _offline_request(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("offline", request=request)


def offline_transport() -> httpx.MockTransport:
    """Return a transport that makes every request fail."""
    return httpx.MockTransport(_offline_request)
