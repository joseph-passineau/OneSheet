"""Routes and protection for the optional PIN."""

from __future__ import annotations

import sqlite3
from collections.abc import Awaitable, Callable
from http import HTTPStatus

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from onesheet.pin import (
    PIN_FORMAT_MESSAGE,
    PIN_REQUIRED_MESSAGE,
    TOO_MANY_TRIES_MESSAGE,
    WRONG_PIN_MESSAGE,
    PinOpenStatus,
    PinService,
    is_valid_pin,
)
from onesheet.settings import SettingsStore

COOKIE_NAME = "onesheet_session"
PROTECTION_BUSY_MESSAGE = "Try again in a moment."
OPEN_API_ROUTES = frozenset(
    {
        "GET /api/health",
        "GET /api/updates",
        "POST /api/pin/open",
        "GET /api/search",
        "POST /api/pick",
        "POST /api/pick/pause",
        "POST /api/pick/resume",
        "POST /api/pick/end",
        "POST /api/light-up",
    }
)
PROTECTED_API_ROUTES = frozenset(
    {
        "GET /api/setup",
        "PUT /api/key",
        "POST /api/setup/done",
        "POST /api/updates/check",
        "POST /api/updates/install",
        "PUT /api/pin",
        "GET /api/settings",
        "PUT /api/settings/idle",
        "PUT /api/settings/playing",
        "PUT /api/settings/protection",
        "PUT /api/settings/language",
        "PUT /api/settings/screen",
        "PUT /api/settings/players",
        "GET /api/players",
        "GET /api/history",
        "POST /api/history/remove",
        "POST /api/history/restore",
        "POST /api/history/clear",
        "GET /api/diagnostics",
        "GET /api/diagnostics/players",
    }
)


async def _json_body(request: Request) -> object:
    try:
        return await request.json()
    except ValueError:
        return None


def _pin_from_body(body: object) -> tuple[bool, object]:
    if not isinstance(body, dict):
        return False, None
    if "pin" not in body:
        return False, None
    return True, body["pin"]


class _ProtectionBusyError(RuntimeError):
    """Raised when the database cannot say whether a PIN protects settings."""


def _protection_active(settings_store: SettingsStore, pin: PinService) -> bool:
    try:
        if not pin.is_set():
            return False
        return settings_store.settings.setup.done
    except sqlite3.OperationalError:
        raise _ProtectionBusyError from None


def _register_pin_middleware(
    app: FastAPI,
    pin: PinService,
    settings_store: SettingsStore,
) -> None:
    @app.middleware("http")
    async def require_pin(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        path = request.url.path
        if path.startswith("/api/"):
            route = f"{request.method} {path}"
            if route not in OPEN_API_ROUTES:
                try:
                    active = _protection_active(settings_store, pin)
                except _ProtectionBusyError:
                    return JSONResponse(
                        status_code=HTTPStatus.SERVICE_UNAVAILABLE,
                        content={"detail": PROTECTION_BUSY_MESSAGE},
                    )
                if active:
                    token = request.cookies.get(COOKIE_NAME)
                    now = pin.now()
                    if not pin.is_open(token, now):
                        return JSONResponse(
                            status_code=HTTPStatus.UNAUTHORIZED,
                            content={"detail": PIN_REQUIRED_MESSAGE},
                        )
        return await call_next(request)


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="strict",
        path="/",
    )


async def _put_pin(request: Request, pin: PinService) -> Response:
    body = await _json_body(request)
    found, value = _pin_from_body(body)
    if not found:
        raise HTTPException(
            status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
            detail=PIN_FORMAT_MESSAGE,
        )
    if value is None:
        pin.remove_pin()
        return Response(status_code=HTTPStatus.NO_CONTENT)
    if not isinstance(value, str) or not is_valid_pin(value):
        raise HTTPException(
            status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
            detail=PIN_FORMAT_MESSAGE,
        )
    token = request.cookies.get(COOKIE_NAME)
    new_token = pin.set_pin(value, token, pin.now())
    response = Response(status_code=HTTPStatus.NO_CONTENT)
    if new_token is not None:
        _set_session_cookie(response, new_token)
    return response


def _register_pin_routes(app: FastAPI, pin: PinService) -> None:
    @app.post("/api/pin/open", status_code=HTTPStatus.NO_CONTENT)
    async def api_pin_open(request: Request) -> Response:
        body = await _json_body(request)
        found, value = _pin_from_body(body)
        result = pin.open(value if found else None, pin.now())
        if result.status is PinOpenStatus.TOO_MANY:
            raise HTTPException(
                status_code=HTTPStatus.TOO_MANY_REQUESTS,
                detail=TOO_MANY_TRIES_MESSAGE,
            )
        if result.status is PinOpenStatus.WRONG or result.token is None:
            raise HTTPException(
                status_code=HTTPStatus.FORBIDDEN,
                detail=WRONG_PIN_MESSAGE,
            )
        response = Response(status_code=HTTPStatus.NO_CONTENT)
        _set_session_cookie(response, result.token)
        return response

    @app.put("/api/pin", status_code=HTTPStatus.NO_CONTENT)
    async def api_put_pin(request: Request) -> Response:
        return await _put_pin(request, pin)


def register_pin_routes(
    app: FastAPI,
    pin: PinService,
    settings_store: SettingsStore,
) -> None:
    """Register the PIN routes and the default protection under /api/."""
    app.state.pin = pin
    _register_pin_middleware(app, pin, settings_store)
    _register_pin_routes(app, pin)
