"""The route that opens a session with the number shown on the display."""

from __future__ import annotations

from http import HTTPStatus

from fastapi import FastAPI, HTTPException, Request, Response

from onesheet.pairing import (
    SETUP_ALREADY_DONE_MESSAGE,
    WRONG_NUMBER_MESSAGE,
    Pairing,
)
from onesheet.settings import SettingsStore
from onesheet.web.pin_routes import (
    open_session_or_error,
    read_json_body,
    set_session_cookie,
    setup_done_or_busy,
)


def _number_from_body(body: object) -> object:
    if not isinstance(body, dict):
        return None
    return body.get("number")


def register_pairing_routes(
    app: FastAPI,
    pairing: Pairing,
    settings_store: SettingsStore,
) -> None:
    """Register the route that opens a session with the pairing number."""
    app.state.pairing = pairing

    @app.post("/api/pairing/open", status_code=HTTPStatus.NO_CONTENT)
    async def api_pairing_open(request: Request) -> Response:
        if setup_done_or_busy(settings_store):
            raise HTTPException(
                status_code=HTTPStatus.CONFLICT,
                detail=SETUP_ALREADY_DONE_MESSAGE,
            )
        body = await read_json_body(request)
        result = pairing.open(_number_from_body(body), pairing.now())
        token = open_session_or_error(result, WRONG_NUMBER_MESSAGE)
        response = Response(status_code=HTTPStatus.NO_CONTENT)
        set_session_cookie(response, token)
        return response
