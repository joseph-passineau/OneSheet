"""Routes and protection for the optional PIN."""

from __future__ import annotations

import sqlite3
from collections.abc import Awaitable, Callable
from http import HTTPStatus

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from onesheet.pairing import PAIRING_REQUIRED_MESSAGE, Pairing
from onesheet.pin import (
    PIN_FORMAT_MESSAGE,
    PIN_REQUIRED_MESSAGE,
    TOO_MANY_TRIES_MESSAGE,
    WRONG_PIN_MESSAGE,
    PinService,
    is_valid_pin,
)
from onesheet.sessions import OpenResult, OpenStatus
from onesheet.settings import SettingsStore

COOKIE_NAME = "onesheet_session"
PROTECTION_BUSY_MESSAGE = "Try again in a moment."
OPEN_API_ROUTES = frozenset(
    {
        "GET /api/health",
        "GET /api/updates",
        "POST /api/pairing/open",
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


async def read_json_body(request: Request) -> object:
    """Return the request's JSON body, or None when it is not JSON."""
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


class ProtectionBusyError(RuntimeError):
    """Raised when the database cannot say whether settings are protected."""


def setup_is_done(settings_store: SettingsStore) -> bool:
    """Return whether the first setup is done, or raise when the database is busy."""
    try:
        return settings_store.settings.setup.done
    except sqlite3.OperationalError:
        raise ProtectionBusyError from None


def setup_done_or_busy(settings_store: SettingsStore) -> bool:
    """Return whether setup is done, or refuse with the busy answer."""
    try:
        return setup_is_done(settings_store)
    except ProtectionBusyError:
        raise HTTPException(
            status_code=HTTPStatus.SERVICE_UNAVAILABLE,
            detail=PROTECTION_BUSY_MESSAGE,
        ) from None


def open_session_or_error(result: OpenResult, wrong_message: str) -> str:
    """Return the new token, or raise the answer for a wrong or blocked try."""
    if result.status is OpenStatus.TOO_MANY:
        raise HTTPException(
            status_code=HTTPStatus.TOO_MANY_REQUESTS,
            detail=TOO_MANY_TRIES_MESSAGE,
        )
    if result.status is OpenStatus.WRONG or result.token is None:
        raise HTTPException(
            status_code=HTTPStatus.FORBIDDEN,
            detail=wrong_message,
        )
    return result.token


def _protection_state(settings_store: SettingsStore, pin: PinService) -> tuple[bool, bool]:
    done = setup_is_done(settings_store)
    if not done:
        return False, False
    try:
        return True, pin.is_set()
    except sqlite3.OperationalError:
        raise ProtectionBusyError from None


def _register_session_middleware(
    app: FastAPI,
    pin: PinService,
    pairing: Pairing,
    settings_store: SettingsStore,
) -> None:
    @app.middleware("http")
    async def require_session(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        path = request.url.path
        if path.startswith("/api/"):
            route = f"{request.method} {path}"
            if route not in OPEN_API_ROUTES:
                try:
                    done, pin_set = _protection_state(settings_store, pin)
                except ProtectionBusyError:
                    return JSONResponse(
                        status_code=HTTPStatus.SERVICE_UNAVAILABLE,
                        content={"detail": PROTECTION_BUSY_MESSAGE},
                    )
                token = request.cookies.get(COOKIE_NAME)
                now = pin.now()
                if not done and not pairing.is_open(token, now):
                    return JSONResponse(
                        status_code=HTTPStatus.UNAUTHORIZED,
                        content={"detail": PAIRING_REQUIRED_MESSAGE, "reason": "pairing"},
                    )
                if done and pin_set and not pin.is_open(token, now):
                    return JSONResponse(
                        status_code=HTTPStatus.UNAUTHORIZED,
                        content={"detail": PIN_REQUIRED_MESSAGE, "reason": "pin"},
                    )
        return await call_next(request)


def set_session_cookie(response: Response, token: str) -> None:
    """Set the session cookie used by the PIN and the pairing number."""
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="strict",
        path="/",
    )


async def _put_pin(request: Request, pin: PinService) -> Response:
    body = await read_json_body(request)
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
        set_session_cookie(response, new_token)
    return response


def _register_pin_routes(
    app: FastAPI,
    pin: PinService,
    settings_store: SettingsStore,
) -> None:
    @app.post("/api/pin/open", status_code=HTTPStatus.NO_CONTENT)
    async def api_pin_open(request: Request) -> Response:
        body = await read_json_body(request)
        found, value = _pin_from_body(body)
        if not setup_done_or_busy(settings_store):
            raise HTTPException(
                status_code=HTTPStatus.FORBIDDEN,
                detail=WRONG_PIN_MESSAGE,
            )
        result = pin.open(value if found else None, pin.now())
        token = open_session_or_error(result, WRONG_PIN_MESSAGE)
        response = Response(status_code=HTTPStatus.NO_CONTENT)
        set_session_cookie(response, token)
        return response

    @app.put("/api/pin", status_code=HTTPStatus.NO_CONTENT)
    async def api_put_pin(request: Request) -> Response:
        return await _put_pin(request, pin)


def register_pin_routes(
    app: FastAPI,
    pin: PinService,
    pairing: Pairing,
    settings_store: SettingsStore,
) -> None:
    """Register the PIN routes and the default protection under /api/."""
    app.state.pin = pin
    _register_session_middleware(app, pin, pairing, settings_store)
    _register_pin_routes(app, pin, settings_store)
