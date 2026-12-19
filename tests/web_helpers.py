"""Helpers for web service tests."""

from __future__ import annotations

from datetime import date, datetime

from engine_helpers import NIGHT_EXPRESS, T0

from onesheet.runner import Clock
from onesheet.titles import Candidate, Title, TitleKind
from onesheet.tmdb_parsing import CatalogError
from onesheet.web.address import AddressTracker
from onesheet.web.view_parts import PosterUrl


def fake_poster_url(path: str, size: str) -> str:
    return f"https://images.test/{size}{path}"


poster_url: PosterUrl = fake_poster_url


class FakeCatalog:
    def __init__(
        self,
        *,
        candidates: list[Candidate] | None = None,
        title: Title | None = NIGHT_EXPRESS,
        search_error: CatalogError | None = None,
        details_error: CatalogError | None = None,
    ) -> None:
        self.candidates = [] if candidates is None else candidates
        self.title = title
        self.search_error = search_error
        self.details_error = details_error
        self.search_calls: list[tuple[str, TitleKind | None]] = []
        self.details_calls: list[tuple[TitleKind, int]] = []
        self.list_calls: list[tuple[date, date]] = []

    def search(self, name: str, kind: TitleKind | None) -> list[Candidate]:
        self.search_calls.append((name, kind))
        if self.search_error is not None:
            raise self.search_error
        return list(self.candidates)

    def details(self, kind: TitleKind, tmdb_id: int) -> Title:
        self.details_calls.append((kind, tmdb_id))
        if self.details_error is not None:
            raise self.details_error
        if self.title is None:
            raise CatalogError("missing title")
        return self.title

    def released_between(self, first: date, last: date) -> list[Candidate]:
        self.list_calls.append((first, last))
        return []


class MutableFinder:
    def __init__(self, address: str | None = "192.0.2.10") -> None:
        self.address = address

    def __call__(self) -> str | None:
        return self.address


def make_tracker(
    finder: MutableFinder | None = None,
) -> tuple[AddressTracker, MutableFinder]:
    actual = MutableFinder() if finder is None else finder
    return AddressTracker(finder=actual), actual


def fixed_clock(now: datetime = T0) -> Clock:
    return lambda: now
