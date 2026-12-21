"""Live event streams for the display and companion pages."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from fastapi import FastAPI
from fastapi.sse import EventSourceResponse, ServerSentEvent

from onesheet.runner import Runner
from onesheet.web.setup_routes import CompanionPresence

CONTENT_EVENT = "content"


async def _content_events(feed: Any) -> AsyncIterator[ServerSentEvent]:
    async for view in feed.listen():
        yield ServerSentEvent(data=view, event=CONTENT_EVENT)


def register_event_routes(
    app: FastAPI,
    runner: Runner,
    presence: CompanionPresence,
) -> None:
    """Register the display and companion live streams."""

    @app.get("/events/display", response_class=EventSourceResponse)
    async def events_display() -> AsyncIterator[ServerSentEvent]:
        async for event in _content_events(runner.display):
            yield event

    @app.get("/events/companion", response_class=EventSourceResponse)
    async def events_companion() -> AsyncIterator[ServerSentEvent]:
        presence.opened()
        runner.notify_change()
        try:
            async for event in _content_events(runner.companion):
                yield event
        finally:
            presence.closed()
            runner.notify_change()
