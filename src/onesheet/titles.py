"""Titles reported by players and titles known to the catalog."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum


class TitleKind(StrEnum):
    """Whether a title is a movie or a TV show."""

    MOVIE = "movie"
    TV = "tv"


@dataclass(frozen=True)
class Candidate:
    """A search result from the catalog."""

    kind: TitleKind
    tmdb_id: int
    name: str
    original_name: str
    year: int | None = None
    poster_path: str | None = None


@dataclass(frozen=True)
class Title:
    """A title with its details."""

    kind: TitleKind
    tmdb_id: int
    name: str
    year: int | None = None
    runtime: timedelta | None = None
    certification: str | None = None
    poster_path: str | None = None


@dataclass(frozen=True)
class ReportedTitle:
    """What a player said is playing."""

    name: str
    kind: TitleKind | None = None
    year: int | None = None
    season: int | None = None
    episode: int | None = None
