"""Made-up titles and a small catalog for the simulator."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

from onesheet.titles import Candidate, Title, TitleKind
from onesheet.tmdb_parsing import CatalogError


def _movie(tmdb_id: int, name: str, year: int, minutes: int, poster: str | None) -> Title:
    return replace(
        Title(
            kind=TitleKind.MOVIE,
            tmdb_id=tmdb_id,
            name=name,
            year=year,
            runtime=timedelta(minutes=minutes),
        ),
        poster_path=poster,
    )


LIGHTHOUSE = replace(
    _movie(10, "The Last Lighthouse", 2024, 132, "/last-lighthouse.svg"),
    certification="PG",
    other_poster_paths=("/last-lighthouse-2.svg", "/last-lighthouse-3.svg"),
)
NIGHT_EXPRESS = replace(
    _movie(11, "Night Express", 2019, 105, "/night-express.svg"),
    certification="R",
    other_poster_paths=(
        "/night-express-2.svg",
        "/night-express-3.svg",
        "/night-express-4.svg",
    ),
)
HOLLOW_ORBIT = replace(
    Title(
        kind=TitleKind.TV,
        tmdb_id=20,
        name="Hollow Orbit",
        year=2024,
        poster_path="/hollow-orbit.svg",
    ),
    certification="14+",
    other_poster_paths=("/hollow-orbit-2.svg", "/hollow-orbit-3.svg"),
)
PAPER_FOXES = replace(
    _movie(30, "Paper Foxes", 2025, 98, "/paper-foxes.svg"),
    certification="G",
)
VELVET_STATIC = replace(
    _movie(40, "Velvet Static", 2026, 118, "/velvet-static.svg"),
    certification="NC-17",
)
QUIET_MERIDIAN = replace(
    _movie(41, "Quiet Meridian", 2026, 112, "/quiet-meridian.svg"),
    certification=None,
)
PAPER_MOON = replace(
    _movie(42, "The Paper Moon", 2026, 96, None),
    certification="PG",
)
INK_AND_EMBER = replace(
    _movie(43, "Ink and Ember", 2026, 104, "/ink-and-ember.svg"),
    certification="G",
)
NORTHBOUND = replace(
    _movie(44, "Northbound", 2026, 121, "/northbound.svg"),
    certification="PG-13",
)
SMALL_HOURS = replace(
    _movie(45, "Small Hours", 2026, 101, "/small-hours.svg"),
    certification="R",
)
COPPER_TIDE = replace(
    _movie(46, "Copper Tide", 2026, 115, "/copper-tide.svg"),
    certification="PG",
)

TITLES = (
    LIGHTHOUSE,
    NIGHT_EXPRESS,
    HOLLOW_ORBIT,
    PAPER_FOXES,
    VELVET_STATIC,
    QUIET_MERIDIAN,
    PAPER_MOON,
    INK_AND_EMBER,
    NORTHBOUND,
    SMALL_HOURS,
    COPPER_TIDE,
)

CANDIDATES = tuple(
    Candidate(
        kind=title.kind,
        tmdb_id=title.tmdb_id,
        name=title.name,
        original_name=title.name,
        year=title.year,
        poster_path=title.poster_path,
    )
    for title in TITLES
)


class SimulatorCatalog:
    """Search and show details from the made-up titles."""

    def search(self, name: str, kind: TitleKind | None) -> list[Candidate]:
        term = name.casefold().strip()
        if not term:
            return []
        found: list[Candidate] = []
        for candidate in CANDIDATES:
            if kind is not None and candidate.kind is not kind:
                continue
            title = candidate.name.casefold()
            if term in title or title in term:
                found.append(candidate)
        return found

    def details(self, kind: TitleKind, tmdb_id: int) -> Title:
        for title in TITLES:
            if title.kind is kind and title.tmdb_id == tmdb_id:
                return title
        raise CatalogError("missing simulator title")

    def released_between(self, first: object, last: object) -> list[Candidate]:
        return []
