"""Live event streams for the display and companion pages."""

from __future__ import annotations

import ipaddress
import logging
import sqlite3
from collections.abc import AsyncIterator
from typing import Any

from fastapi import FastAPI, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent

from onesheet.pairing import Pairing
from onesheet.runner import Runner
from onesheet.settings import SettingsStore
from onesheet.web.display_view import DisplayView, add_setup_pairing_line
from onesheet.web.setup_routes import CompanionPresence

CONTENT_EVENT = "content"

_LOGGER = logging.getLogger(__name__)


async def _content_views(feed: Any) -> AsyncIterator[Any]:
    async for view in feed.listen():
        yield view


def is_loopback_address(host: str | None) -> bool:
    """Return whether an address names the computer itself."""
    if not host:
        return False
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _client_is_local(request: Request) -> bool:
    client = request.client
    return is_loopback_address(client.host if client is not None else None)


def _setup_is_done(store: SettingsStore) -> bool:
    try:
        return store.settings.setup.done
    except sqlite3.OperationalError as error:
        _LOGGER.warning("Could not read setup state for the display: %s", error)
        return True


def register_event_routes(
    app: FastAPI,
    runner: Runner,
    presence: CompanionPresence,
    pairing: Pairing,
    settings_store: SettingsStore,
) -> None:
    """Register the display and companion live streams."""

    @app.get("/events/display", response_class=EventSourceResponse)
    async def events_display(request: Request) -> AsyncIterator[ServerSentEvent]:
        local = _client_is_local(request)
        async for shared_view in _content_views(runner.display):
            view = shared_view
            if isinstance(view, DisplayView):
                view = add_setup_pairing_line(
                    view,
                    setup_done=_setup_is_done(settings_store),
                    local=local,
                    number=pairing.number,
                )
            yield ServerSentEvent(data=view, event=CONTENT_EVENT)

    @app.get("/events/companion", response_class=EventSourceResponse)
    async def events_companion() -> AsyncIterator[ServerSentEvent]:
        presence.opened()
        runner.notify_change()
        try:
            async for view in _content_views(runner.companion):
                yield ServerSentEvent(data=view, event=CONTENT_EVENT)
        finally:
            presence.closed()
            runner.notify_change()
