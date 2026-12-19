"""Keep the TMDB title cache ready for idle posters."""

from __future__ import annotations

import asyncio
import logging
import sqlite3
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import partial
from typing import Protocol

from onesheet.background import notify_wakeup, run_in_daemon, wait_for_wake
from onesheet.history import HistoryTitle
from onesheet.idle import (
    COMING_SOON,
    COMING_SOON_DAYS,
    JUST_RELEASED,
    JUST_RELEASED_DAYS,
    PREVIOUSLY_SHOWN,
    IdleLists,
)
from onesheet.runner import Clock
from onesheet.settings import IdleKind, IdleSettings
from onesheet.title_cache import TitleCache
from onesheet.titles import Candidate, Title, TitleKind
from onesheet.tmdb import POSTER_LANGUAGE
from onesheet.tmdb_parsing import CatalogError, CatalogNotFoundError

REFRESH_INTERVAL = timedelta(hours=1)
RETRY_DELAY = timedelta(minutes=10)
LIST_MAX_AGE = timedelta(hours=24)
TITLE_MAX_AGE = timedelta(days=7)

_LOGGER = logging.getLogger(__name__)


class IdleCatalog(Protocol):
    """What the updater needs from the TMDB catalog."""

    def released_between(self, first: date, last: date) -> list[Candidate]: ...

    def details(self, kind: TitleKind, tmdb_id: int) -> Title: ...


@dataclass(frozen=True)
class IdleConfig:
    """How to read the current settings and history for idle posters."""

    settings: Callable[[], IdleSettings]
    history: Callable[[], Sequence[HistoryTitle]]
    language: str = POSTER_LANGUAGE
    on_lists: Callable[[IdleLists], None] | None = None


class IdleUpdater:
    """Fetch stale lists and title details, one request at a time."""

    def __init__(
        self,
        catalog: IdleCatalog,
        cache: TitleCache,
        clock: Clock,
        config: IdleConfig,
    ) -> None:
        self._catalog = catalog
        self._cache = cache
        self._clock = clock
        self._config = config
        self._language = config.language
        self._retry_at: datetime | None = None
        self._lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._wake: asyncio.Event | None = None
        self._pending = False

    def set_language(self, language: str) -> None:
        """Use a new poster language for the next refresh."""
        self._language = language

    def notify_change(self) -> None:
        """Ask the updater to look again at once, safely from any thread."""
        with self._lock:
            loop = self._loop
            wake = self._wake
            if loop is None or wake is None:
                self._pending = True
                return
        notify_wakeup(loop, wake)

    def _list_range(self, kind: IdleKind, today: date) -> tuple[date, date]:
        if kind is COMING_SOON:
            return today + timedelta(days=1), today + timedelta(days=COMING_SOON_DAYS)
        return today - timedelta(days=JUST_RELEASED_DAYS), today

    def _list_is_fresh(self, name: str, now: datetime) -> bool:
        identifiers = self._cache.get_list(name, now)
        fetched = self._cache.list_fetched_at(name)
        if identifiers is None or fetched is None:
            return False
        return now - fetched < LIST_MAX_AGE

    async def _ensure_list(self, kind: IdleKind, now: datetime) -> list[int]:
        name = kind.value
        if self._list_is_fresh(name, now):
            return self._cache.get_list(name, now) or []
        first, last = self._list_range(kind, now.date())
        candidates = await run_in_daemon(partial(self._catalog.released_between, first, last))
        identifiers: list[int] = []
        seen: set[int] = set()
        for candidate in candidates:
            if candidate.tmdb_id not in seen:
                seen.add(candidate.tmdb_id)
                identifiers.append(candidate.tmdb_id)
        self._cache.save_list(name, identifiers, now)
        _LOGGER.info("Fetched %s list with %d identifiers", name, len(identifiers))
        return identifiers

    def _title_is_fresh(self, kind: TitleKind, tmdb_id: int, language: str, now: datetime) -> bool:
        title = self._cache.get_title(kind, tmdb_id, language, now)
        fetched = self._cache.title_fetched_at(kind, tmdb_id, language)
        if title is None or fetched is None:
            return False
        return now - fetched < TITLE_MAX_AGE

    async def _ensure_title(self, kind: TitleKind, tmdb_id: int, now: datetime) -> None:
        language = self._language
        if self._title_is_fresh(kind, tmdb_id, language, now):
            return
        try:
            title = await run_in_daemon(partial(self._catalog.details, kind, tmdb_id))
        except CatalogNotFoundError as error:
            _LOGGER.warning("Skipping missing TMDB title %s %d: %s", kind.value, tmdb_id, error)
            return
        self._cache.save_title(title, language, now)

    def _notify_lists(self) -> None:
        if self._config.on_lists is None:
            return
        try:
            self._config.on_lists(self.current_lists())
        except sqlite3.OperationalError as error:
            self._retry_at = self._clock() + RETRY_DELAY
            _LOGGER.warning("Could not read the database for idle posters: %s", error)

    async def _fetch_needed(self, now: datetime) -> None:
        settings = self._config.settings()
        for kind in settings.kinds:
            if kind is PREVIOUSLY_SHOWN:
                items = self._config.history()
                for index, item in enumerate(items):
                    await self._ensure_title(item.kind, item.tmdb_id, now)
                    if index == 0:
                        self._notify_lists()
                continue
            identifiers = await self._ensure_list(kind, now)
            for index, tmdb_id in enumerate(identifiers):
                await self._ensure_title(TitleKind.MOVIE, tmdb_id, now)
                if index == 0:
                    self._notify_lists()

    def _cached_title(
        self, kind: TitleKind, tmdb_id: int, language: str, now: datetime
    ) -> Title | None:
        title = self._cache.get_title(kind, tmdb_id, language, now)
        if title is not None:
            return title
        return self._cache.get_title_in_any_language(kind, tmdb_id, now)

    def _cached_movie_titles(
        self,
        tmdb_ids: Sequence[int],
        now: datetime,
        details: dict[tuple[TitleKind, int], Title],
    ) -> list[Title]:
        language = self._language
        titles: list[Title] = []
        for tmdb_id in tmdb_ids:
            title = self._cached_title(TitleKind.MOVIE, tmdb_id, language, now)
            if title is not None:
                details[(title.kind, title.tmdb_id)] = title
                titles.append(title)
        return titles

    def current_lists(self) -> IdleLists:
        """Build the available title lists from the cache and current settings."""
        settings = self._config.settings()
        now = self._clock()
        language = self._language
        details: dict[tuple[TitleKind, int], Title] = {}
        if PREVIOUSLY_SHOWN in settings.kinds:
            for item in self._config.history():
                title = self._cached_title(item.kind, item.tmdb_id, language, now)
                if title is not None:
                    details[(title.kind, title.tmdb_id)] = title
        coming: list[Title] = []
        just: list[Title] = []
        if COMING_SOON in settings.kinds or JUST_RELEASED in settings.kinds:
            coming_ids = self._cache.get_list(COMING_SOON.value, now) or []
            just_ids = self._cache.get_list(JUST_RELEASED.value, now) or []
            coming = self._cached_movie_titles(coming_ids, now, details)
            just = self._cached_movie_titles(just_ids, now, details)
        return IdleLists(coming_soon=coming, just_released=just, details=details)

    async def refresh(self) -> None:
        """Bring the cache up to date once, keeping old entries on failure."""
        now = self._clock()
        try:
            self._cache.purge(now)
            await self._fetch_needed(now)
        except CatalogError as error:
            self._retry_at = self._clock() + RETRY_DELAY
            _LOGGER.warning("Could not refresh the TMDB title cache: %s", error)
        except sqlite3.OperationalError as error:
            self._retry_at = self._clock() + RETRY_DELAY
            _LOGGER.warning("Could not use the database while refreshing idle posters: %s", error)
        else:
            self._retry_at = None
        self._notify_lists()

    def _next_wait_seconds(self, now: datetime) -> float:
        next_at = now + REFRESH_INTERVAL
        if self._retry_at is not None and self._retry_at < next_at:
            next_at = self._retry_at
        return max(0.0, (next_at - now).total_seconds())

    async def run(self) -> None:
        """Refresh at start, every hour, and at once after a change."""
        self._wake = asyncio.Event()
        with self._lock:
            self._loop = asyncio.get_running_loop()
            if self._pending:
                self._wake.set()
                self._pending = False
        try:
            while True:
                self._wake.clear()
                await self.refresh()
                if self._wake.is_set():
                    continue
                delay = self._next_wait_seconds(self._clock())
                await wait_for_wake(self._wake, delay)
        except asyncio.CancelledError:
            raise
        finally:
            with self._lock:
                self._loop = None
                self._wake = None
