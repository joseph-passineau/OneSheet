"""Refuse changes that come from another site."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from http import HTTPStatus
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, Response

from onesheet.web.routes import HTTP_PORT

SAFE_METHODS = frozenset({"GET", "HEAD"})
NO_CACHE = "no-cache"
NO_CACHE_PATHS = frozenset({"/", "/display"})
STATIC_PREFIX = "/static"


def needs_no_cache(path: str) -> bool:
    """Return whether a page or a static file must be revalidated by the browser."""
    return path in NO_CACHE_PATHS or path == STATIC_PREFIX or path.startswith(f"{STATIC_PREFIX}/")


def same_host_and_port(origin: str, host: str | None) -> bool:
    """Return whether an Origin header names the same site as Host."""
    if host is None:
        return False
    try:
        origin_parts = urlsplit(origin)
        host_parts = urlsplit(f"//{host}")
    except ValueError:
        return False
    if (
        origin_parts.scheme not in ("http", "https")
        or not origin_parts.hostname
        or not host_parts.hostname
    ):
        return False
    if origin_parts.hostname.lower() != host_parts.hostname.lower():
        return False
    default_port = 443 if origin_parts.scheme == "https" else HTTP_PORT
    try:
        origin_port = origin_parts.port if origin_parts.port is not None else default_port
        host_port = host_parts.port if host_parts.port is not None else HTTP_PORT
    except ValueError:
        return False
    return origin_port == host_port


def register_web_middleware(app: FastAPI) -> None:
    """Refuse changes from other sites and keep pages and scripts revalidated."""

    @app.middleware("http")
    async def reject_cross_site_changes(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if request.method not in SAFE_METHODS:
            origin = request.headers.get("origin")
            if origin is not None and not same_host_and_port(origin, request.headers.get("host")):
                return Response(status_code=HTTPStatus.FORBIDDEN)
        response = await call_next(request)
        if needs_no_cache(request.url.path):
            response.headers["Cache-Control"] = NO_CACHE
        return response
