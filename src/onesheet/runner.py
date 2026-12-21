"""The one place where threads and async code meet."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import threading
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import partial
from typing import Any

from onesheet.background import run_in_daemon
from onesheet.cast.entries import Entry
from onesheet.engine import Engine, EngineState
from onesheet.feed import Feed
from onesheet.match_results import MatchRequest
from onesheet.matching import MatchResult, find_match
from onesheet.tmdb import Catalog

Clock = Callable[[], datetime]
ViewBuilder = Callable[[EngineState, datetime], tuple[Any, Any]]
StateHook = Callable[[EngineState, datetime], None]

REFRESH_INTERVAL_SECONDS = 1.0
MAX_LOOKUPS = 2

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class RunnerOptions:
    """The optional extensions given to a runner at creation."""

    view_builder: ViewBuilder | None = None
    on_state: StateHook | None = None


class Runner:
    """Feed recorded entries to the engine and publish its state."""

    def __init__(
        self,
        engine: Engine,
        catalog: Catalog,
        clock: Clock,
        options: RunnerOptions | None = None,
    ) -> None:
        self._engine = engine
        self._catalog = catalog
        self._clock = clock
        self._options = RunnerOptions() if options is None else options
        self.display: Feed[Any] = Feed()
        self.companion: Feed[Any] = Feed()
        self._loop: asyncio.AbstractEventLoop | None = None
        with contextlib.suppress(RuntimeError):
            self._loop = asyncio.get_running_loop()
        self._wake: asyncio.Event | None = None
        self._pending: deque[MatchRequest] = deque()
        self._active: set[asyncio.Task[MatchResult]] = set()
        self._failure: BaseException | None = None
        self.ready = threading.Event()
        self.published = threading.Event()
        self.playing = False
        self._started = False
        self._early_lock = threading.Lock()
        self._early: deque[Entry] = deque()

    def record(self, entry: Entry) -> None:
        """Pass an entry to the event loop, safely from any thread."""
        with self._early_lock:
            loop = self._loop
            if not self._started:
                if loop is None:
                    self._early.append(entry)
                    return
            elif loop is None:
                return
        if loop is None or loop.is_closed():
            return
        try:
            loop.call_soon_threadsafe(self._on_entry, entry)
        except RuntimeError:
            return

    def notify_change(self) -> None:
        """Ask the runner to publish a new state soon, safely from any thread."""
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        try:
            loop.call_soon_threadsafe(self._wake_up)
        except RuntimeError:
            return

    def _wake_up(self) -> None:
        if self._wake is not None:
            self._wake.set()

    def _on_entry(self, entry: Entry) -> None:
        try:
            self._engine.handle(entry)
        except Exception as error:
            self._failure = error
            self._wake_up()
            raise
        self._wake_up()

    def _publish(self, state: EngineState, now: datetime) -> None:
        builder = self._options.view_builder
        if builder is None:
            display_view, companion_view = state, state
        else:
            display_view, companion_view = builder(state, now)
        display_changed = self.display.publish(display_view)
        self.companion.publish(companion_view)
        self.playing = state.choice is not None
        self.published.set()
        if display_changed:
            _LOGGER.info("Display changed: %r", display_view)

    def forget_lookups(self) -> None:
        """Drop pending lookups and cancel running ones, as after a language change."""
        self._pending.clear()
        for task in list(self._active):
            task.cancel()

    def _lookup_done(self, request: MatchRequest, task: asyncio.Task[MatchResult]) -> None:
        self._active.discard(task)
        if task.cancelled():
            return
        error = task.exception()
        if error is not None:
            self._failure = error
        else:
            self._engine.match_finished(request, task.result(), self._clock())
        self._wake_up()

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
        return await run_in_daemon(partial(find_match, request.reported, duration, self._catalog))

    def _refresh(self) -> None:
        now = self._clock()
        state = self._engine.state(now)
        if self._options.on_state is not None:
            self._options.on_state(state, now)
        self._publish(state, now)
        self._schedule_lookups(now)

    def close_feeds(self) -> None:
        """End every display and companion listener."""
        self.display.close()
        self.companion.close()

    async def run(self) -> None:
        """Refresh after every change and at least once per second."""
        self._wake = asyncio.Event()
        with self._early_lock:
            self._loop = asyncio.get_running_loop()
            self._started = True
            early = list(self._early)
            self._early.clear()
        try:
            for entry in early:
                self._engine.handle(entry)
            self.ready.set()
            while True:
                if self._failure is not None:
                    raise self._failure
                self._refresh()
                self._wake.clear()
                with contextlib.suppress(TimeoutError):
                    # asyncio.wait_for can lose a request to stop; asyncio.timeout does not.
                    async with asyncio.timeout(REFRESH_INTERVAL_SECONDS):
                        await self._wake.wait()
        except asyncio.CancelledError:
            raise
        except Exception:
            _LOGGER.exception("The runner failed")
            self.close_feeds()
            raise
        finally:
            for task in list(self._active):
                task.cancel()
