"""Shared helpers for matching tests."""

from __future__ import annotations

from datetime import timedelta

from onesheet.matching import MatchReason, find_match
from onesheet.playback import ReportedTitle
from onesheet.titles import Candidate, Title, TitleKind
from onesheet.tmdb_parsing import CatalogError


class FakeCatalog:
    def __init__(
        self,
        candidates: list[Candidate],
        details: dict[tuple[TitleKind, int], Title] | None = None,
        *,
        search_error: bool = False,
        details_error: bool = False,
    ) -> None:
        self.candidates = candidates
        self.details_by_id = details or {}
        self.search_error = search_error
        self.details_error = details_error
        self.search_calls: list[tuple[str, TitleKind | None]] = []

    def search(self, name: str, kind: TitleKind | None) -> list[Candidate]:
        self.search_calls.append((name, kind))
        if self.search_error:
            raise CatalogError("search failed")
        if kind is None:
            return list(self.candidates)
        return [candidate for candidate in self.candidates if candidate.kind is kind]

    def details(self, kind: TitleKind, tmdb_id: int) -> Title:
        if self.details_error:
            raise CatalogError("details failed")
        return self.details_by_id[(kind, tmdb_id)]


def make_candidate(
    kind: TitleKind = TitleKind.MOVIE,
    tmdb_id: int = 1,
    name: str = "The Last Lighthouse",
    original: str | None = None,
    year: int | None = None,
) -> Candidate:
    return Candidate(
        kind=kind,
        tmdb_id=tmdb_id,
        name=name,
        original_name=original or name,
        year=year,
    )


def make_title(
    kind: TitleKind = TitleKind.MOVIE,
    tmdb_id: int = 1,
    name: str = "The Last Lighthouse",
    runtime: timedelta | None = None,
    year: int | None = None,
) -> Title:
    return Title(kind=kind, tmdb_id=tmdb_id, name=name, year=year, runtime=runtime)


def find_one(
    reported: ReportedTitle,
    details: dict[tuple[TitleKind, int], Title],
    candidates: list[Candidate],
    duration: timedelta | None = None,
) -> tuple[MatchReason, Title | None]:
    result = find_match(reported, duration, FakeCatalog(candidates, details))
    return result.reason, result.title
