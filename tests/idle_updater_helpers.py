"""Shared fake catalog and setup helpers for idle updater tests."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from idle_helpers import START

from onesheet.database import open_database
from onesheet.history import HistoryTitle
from onesheet.idle import IdleLists
from onesheet.idle_updater import IdleCatalog, IdleConfig, IdleUpdater
from onesheet.runner import Clock
from onesheet.settings import IdleSettings
from onesheet.title_cache import TitleCache
from onesheet.titles import Candidate, Title, TitleKind
from onesheet.tmdb_parsing import CatalogError, CatalogNotFoundError

FIVE_SECONDS = 5.0


class FakeClock:
    def __init__(self, now: datetime = START) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


def candidate(tmdb_id: int) -> Candidate:
    return Candidate(
        kind=TitleKind.MOVIE,
        tmdb_id=tmdb_id,
        name=f"Film {tmdb_id}",
        original_name=f"Film {tmdb_id}",
        year=2027,
        poster_path=f"/film-{tmdb_id}.svg",
    )


class FakeCatalog:
    def __init__(
        self,
        candidate_lists: dict[tuple[date, date], list[Candidate]] | None = None,
        titles: dict[tuple[TitleKind, int], Title] | None = None,
        error: str | None = None,
    ) -> None:
        self.candidate_lists = candidate_lists or {}
        self.titles = titles or {}
        self.error = error
        self.calls: list[tuple[object, ...]] = []
        self.threads: list[threading.Thread] = []
        self.lock = threading.Lock()
        self.active = 0
        self.max_active = 0
        self.started = threading.Event()
        self.release = threading.Event()
        self.block = False

    def _begin(self, call: tuple[object, ...]) -> None:
        with self.lock:
            self.calls.append(call)
            self.threads.append(threading.current_thread())
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        if self.block:
            self.started.set()
            self.release.wait(FIVE_SECONDS)
        time.sleep(0.005)

    def _end(self) -> None:
        with self.lock:
            self.active -= 1

    def released_between(self, first: date, last: date) -> list[Candidate]:
        self._begin(("list", first, last))
        try:
            if self.error is not None:
                raise CatalogError(self.error)
            return list(self.candidate_lists.get((first, last), []))
        finally:
            self._end()

    def details(self, kind: TitleKind, tmdb_id: int) -> Title:
        self._begin(("details", kind, tmdb_id))
        try:
            if self.error is not None:
                raise CatalogError(self.error)
            title = self.titles.get((kind, tmdb_id))
            if title is None:
                raise CatalogNotFoundError("missing fake title")
            return title
        finally:
            self._end()


@dataclass(frozen=True)
class UpdaterSetup:
    settings: Callable[[], IdleSettings]
    history: Callable[[], Sequence[HistoryTitle]]
    on_lists: Callable[[IdleLists], None] | None = None
    clock: Clock | None = None


def build_updater(
    tmp_path: Path, catalog: IdleCatalog, setup: UpdaterSetup
) -> tuple[IdleUpdater, TitleCache]:
    connection = open_database(tmp_path / "onesheet.db")
    cache = TitleCache(connection)
    clock: Clock = FakeClock() if setup.clock is None else setup.clock
    config = IdleConfig(
        settings=setup.settings,
        history=setup.history,
        language="en-CA",
        on_lists=setup.on_lists,
    )
    return IdleUpdater(catalog, cache, clock, config), cache
