"""The one place where threads and async code meet."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections import deque
from collections.abc import Callable
from datetime import datetime, timedelta
from functools import partial

from onesheet.cast.entries import Entry
from onesheet.engine import Engine, EngineState, MatchRequest
from onesheet.feed import Feed
from onesheet.matching import MatchResult, find_match
from onesheet.tmdb import Catalog

Clock = Callable[[], datetime]

REFRESH_INTERVAL_SECONDS = 1.0
MAX_LOOKUPS = 2

_LOGGER = logging.getLogger(__name__)


class Runner:
    """Feed recorded entries to the engine and publish its state."""

    def __init__(self, engine: Engine, catalog: Catalog, clock: Clock) -> None:
        self._engine = engine
        self._catalog = catalog
        self._clock = clock
        self.display: Feed[EngineState] = Feed()
        self.companion: Feed[EngineState] = Feed()
        self._loop: asyncio.AbstractEventLoop | None = None
        with contextlib.suppress(RuntimeError):
            self._loop = asyncio.get_running_loop()
        self._wake: asyncio.Event | None = None
        self._pending: deque[MatchRequest] = deque()
        self._active: set[asyncio.Task[MatchResult]] = set()
        self._failure: BaseException | None = None

    def record(self, entry: Entry) -> None:
        """Pass an entry to the event loop, safely from any thread."""
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        try:
            loop.call_soon_threadsafe(self._on_entry, entry)
        except RuntimeError:
            return

    def _on_entry(self, entry: Entry) -> None:
        self._engine.handle(entry)
        if self._wake is not None:
            self._wake.set()

    def _publish(self, state: EngineState, now: datetime) -> None:
        self.display.publish(state)
        self.companion.publish(state)

    def _lookup_done(self, request: MatchRequest, task: asyncio.Task[MatchResult]) -> None:
        self._active.discard(task)
        if task.cancelled():
            return
        error = task.exception()
        if error is not None:
            self._failure = error
        else:
            self._engine.match_finished(request, task.result(), self._clock())
        if self._wake is not None:
            self._wake.set()

    def _schedule_lookups(self, now: datetime) -> None:
        self._pending.extend(self._engine.match_requests(now))
        loop = self._loop
        if loop is None:
            return
        while len(self._active) < MAX_LOOKUPS and self._pending:
            request = self._pending.popleft()
            task = loop.create_task(self._lookup(request))
            self._active.add(task)
            task.add_done_callback(partial(self._lookup_done, request))

    async def _lookup(self, request: MatchRequest) -> MatchResult:
        duration = (
            timedelta(minutes=request.duration_minutes)
            if request.duration_minutes is not None
            else None
        )
        return await asyncio.to_thread(find_match, request.reported, duration, self._catalog)

    def _refresh(self) -> None:
        now = self._clock()
        state = self._engine.state(now)
        self._publish(state, now)
        self._schedule_lookups(now)

    def _close_feeds(self) -> None:
        self.display.close()
        self.companion.close()

    async def run(self) -> None:
        """Refresh after every change and at least once per second."""
        self._loop = asyncio.get_running_loop()
        self._wake = asyncio.Event()
        try:
            while True:
                if self._failure is not None:
                    raise self._failure
                self._refresh()
                self._wake.clear()
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(self._wake.wait(), REFRESH_INTERVAL_SECONDS)
        except asyncio.CancelledError:
            raise
        except Exception:
            _LOGGER.exception("The runner failed")
            self._close_feeds()
            raise
        finally:
            for task in list(self._active):
                task.cancel()
