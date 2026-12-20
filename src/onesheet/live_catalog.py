"""Route catalog calls to the client for the current TMDB key and language."""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import TypeVar

import httpx

from onesheet.log_files import hide_from_logs
from onesheet.titles import Candidate, Title, TitleKind
from onesheet.tmdb import TmdbCatalog, create_client
from onesheet.tmdb_parsing import CatalogError

NO_KEY_MESSAGE = "No TMDB key yet"
CatalogResult = TypeVar("CatalogResult")


@dataclass
class _ActiveCatalog:
    catalog: TmdbCatalog
    client: httpx.Client
    active: int = 0
    retired: bool = False
    closed: bool = False


class LiveCatalog:
    """Use the current TMDB key and language for every catalog call."""

    def __init__(
        self,
        transport: httpx.BaseTransport | None = None,
        on_secret: Callable[[str], None] = hide_from_logs,
    ) -> None:
        self._transport = transport
        self._on_secret = on_secret
        self._lock = threading.Lock()
        self._current: _ActiveCatalog | None = None

    def use(self, token: str | None, language: str) -> None:
        """Replace the catalog with one for this key and language."""
        new: _ActiveCatalog | None = None
        if token:
            self._on_secret(token)
            client = create_client(token, transport=self._transport)
            new = _ActiveCatalog(catalog=TmdbCatalog(client, language), client=client)
        old: _ActiveCatalog | None
        with self._lock:
            old = self._current
            self._current = new
            if old is not None:
                old.retired = True
        self._close_if_idle(old)

    def close(self) -> None:
        """Retire the current catalog, closing it once no request uses it."""
        old: _ActiveCatalog | None
        with self._lock:
            old = self._current
            self._current = None
            if old is not None:
                old.retired = True
        self._close_if_idle(old)

    def _close_if_idle(self, entry: _ActiveCatalog | None) -> None:
        if entry is None:
            return
        should_close = False
        with self._lock:
            if entry.retired and entry.active == 0 and not entry.closed:
                entry.closed = True
                should_close = True
        if should_close:
            entry.client.close()

    def _call(self, function: Callable[[TmdbCatalog], CatalogResult]) -> CatalogResult:
        with self._lock:
            entry = self._current
            if entry is None:
                raise CatalogError(NO_KEY_MESSAGE)
            entry.active += 1
        try:
            return function(entry.catalog)
        finally:
            with self._lock:
                entry.active -= 1
            self._close_if_idle(entry)

    def search(self, name: str, kind: TitleKind | None) -> list[Candidate]:
        """Search with the current TMDB key and language."""
        return self._call(lambda catalog: catalog.search(name, kind))

    def details(self, kind: TitleKind, tmdb_id: int) -> Title:
        """Fetch title details with the current key and language."""
        return self._call(lambda catalog: catalog.details(kind, tmdb_id))

    def released_between(self, first: date, last: date) -> list[Candidate]:
        """Fetch released movies with the current key and language."""
        return self._call(lambda catalog: catalog.released_between(first, last))
