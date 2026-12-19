"""Download the posters the display may show now and keep the folder tidy."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import partial

import httpx

from onesheet.background import run_in_daemon, wait_for_wake
from onesheet.idle import IdlePoster
from onesheet.idle_rotation import PosterSource
from onesheet.poster_store import PosterStore, download_poster, poster_filename
from onesheet.runner import Clock
from onesheet.titles import Title
from onesheet.tmdb_parsing import CatalogError

RETRY_DELAY = timedelta(minutes=10)
CLEANUP_INTERVAL = timedelta(hours=1)
MAX_CONSECUTIVE_FAILURES = 3
MAX_STORED_POSTERS = 500

_LOGGER = logging.getLogger(__name__)


def _title_paths(title: Title) -> list[str]:
    paths: list[str] = []
    if title.poster_path and title.poster_path.strip():
        paths.append(title.poster_path.strip())
    for path in title.other_poster_paths:
        if path and path.strip() and path.strip() not in paths:
            paths.append(path.strip())
    return paths


def _idle_posters(idle: PosterSource) -> Iterable[IdlePoster]:
    if isinstance(idle, Mapping):
        for group in idle.values():
            yield from group
    else:
        yield from idle


def _add_wanted(wanted: list[str], seen: set[str], path: str) -> bool:
    if path in seen:
        return True
    if len(wanted) >= MAX_STORED_POSTERS:
        return False
    seen.add(path)
    wanted.append(path)
    return True


def wanted_posters(playing: Title | None, idle: PosterSource) -> list[str]:
    """Return the playing title's posters, then one for each idle title."""
    wanted: list[str] = []
    seen: set[str] = set()
    for path in _title_paths(playing) if playing is not None else ():
        if not _add_wanted(wanted, seen, path):
            return wanted
    for poster in _idle_posters(idle):
        poster_path = poster.title.poster_path
        if (
            poster_path
            and poster_path.strip()
            and not _add_wanted(wanted, seen, poster_path.strip())
        ):
            break
    return wanted


@dataclass(frozen=True)
class PosterKeeperConfig:
    """How to read what the display may show and report each arrival."""

    playing: Callable[[], Title | None]
    idle: Callable[[], PosterSource]
    on_poster: Callable[[str], None] | None = None


@dataclass
class _KeeperState:
    next_cleanup: datetime
    last_wanted: tuple[str, ...] | None = None
    failed_until: dict[str, datetime] = field(default_factory=dict)
    stop_until: datetime | None = None
    consecutive: int = 0

    def use_wanted(self, wanted: tuple[str, ...]) -> None:
        if wanted != self.last_wanted:
            self.last_wanted = wanted
            self.failed_until.clear()
            self.stop_until = None
            self.consecutive = 0


class PosterKeeper:
    """Keep the poster folder equal to what the display may show now."""

    def __init__(
        self,
        store: PosterStore,
        client: httpx.Client,
        clock: Clock,
        config: PosterKeeperConfig,
    ) -> None:
        self._store = store
        self._client = client
        self._clock = clock
        self._config = config
        self._loop: asyncio.AbstractEventLoop | None = None
        self._wake: asyncio.Event | None = None

    def notify_change(self) -> None:
        """Ask the keeper to start again at once, safely from any thread."""
        loop = self._loop
        wake = self._wake
        if loop is None or wake is None or loop.is_closed():
            return
        try:
            loop.call_soon_threadsafe(wake.set)
        except RuntimeError:
            return

    def _wake_is_set(self) -> bool:
        return self._wake is not None and self._wake.is_set()

    async def _download_one(self, path: str) -> bytes:
        return await run_in_daemon(partial(download_poster, self._client, path))

    async def _clean(self, wanted: tuple[str, ...]) -> datetime:
        try:
            await self._store.keep_only(wanted)
        except OSError as error:
            _LOGGER.warning("Could not clean the poster folder: %s", error)
            return self._clock() + RETRY_DELAY
        return self._clock() + CLEANUP_INTERVAL

    async def _maintain(self, state: _KeeperState, wanted: tuple[str, ...]) -> None:
        now = self._clock()
        if now >= state.next_cleanup:
            state.next_cleanup = await self._clean(wanted)
        if state.stop_until is not None and now >= state.stop_until:
            state.stop_until = None

    async def run(self) -> None:
        """Download missing posters, retry failures and clean the folder."""
        wake = asyncio.Event()
        self._wake = wake
        self._loop = asyncio.get_running_loop()
        state = _KeeperState(next_cleanup=self._clock())
        try:
            while True:
                wake.clear()
                wanted = tuple(wanted_posters(self._config.playing(), self._config.idle()))
                state.use_wanted(wanted)
                await self._maintain(state, wanted)
                if state.stop_until is None:
                    await self._download_pass(state, wanted)
                if wake.is_set():
                    continue
                delay = self._wait_seconds(state, wanted)
                await wait_for_wake(wake, delay)
        except asyncio.CancelledError:
            raise
        finally:
            self._loop = None
            self._wake = None

    def _skip_path(self, path: str, state: _KeeperState) -> bool:
        if poster_filename(path) is None:
            return True
        if self._store.has(path):
            state.failed_until.pop(path, None)
            return True
        retry_at = state.failed_until.get(path)
        return retry_at is not None and self._clock() < retry_at

    async def _download_pass(self, state: _KeeperState, wanted: tuple[str, ...]) -> None:
        fresh = [path for path in wanted if path not in state.failed_until]
        failed = [path for path in wanted if path in state.failed_until]
        for path in (*fresh, *failed):
            if self._wake_is_set() or state.stop_until is not None:
                break
            if self._skip_path(path, state):
                continue
            try:
                content = await self._download_one(path)
            except CatalogError as error:
                _LOGGER.warning("Could not download poster %s: %s", path, error)
                state.consecutive += 1
                state.failed_until[path] = self._clock() + RETRY_DELAY
                if state.consecutive >= MAX_CONSECUTIVE_FAILURES:
                    state.stop_until = self._clock() + RETRY_DELAY
                    state.consecutive = 0
                    break
                continue
            try:
                await self._store.save(path, content)
            except OSError as error:
                _LOGGER.warning("Could not save poster %s: %s", path, error)
                state.stop_until = self._clock() + RETRY_DELAY
                break
            state.consecutive = 0
            state.failed_until.pop(path, None)
            if self._config.on_poster is not None:
                self._config.on_poster(path)

    def _wait_seconds(self, state: _KeeperState, wanted: tuple[str, ...]) -> float:
        now = self._clock()
        times = [state.next_cleanup]
        if state.stop_until is not None:
            times.append(state.stop_until)
        for path in wanted:
            if self._store.has(path):
                continue
            retry_at = state.failed_until.get(path)
            if retry_at is not None:
                times.append(retry_at if retry_at > now else now)
        target = min(times)
        if state.stop_until is not None:
            target = max(target, state.stop_until)
        return max(0.0, (target - now).total_seconds())
