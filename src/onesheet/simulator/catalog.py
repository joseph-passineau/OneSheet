"""Made-up titles and a small catalog for the simulator."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

from onesheet.titles import Candidate, Title, TitleKind
from onesheet.tmdb_parsing import CatalogError


def _movie(tmdb_id: int, name: str, year: int, minutes: int, poster: str) -> Title:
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
)
NIGHT_EXPRESS = replace(
    _movie(11, "Night Express", 2019, 105, "/night-express.svg"),
    certification="R",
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
)
PAPER_FOXES = replace(
    _movie(30, "Paper Foxes", 2025, 98, "/paper-foxes.svg"),
    certification="G",
)

TITLES = (LIGHTHOUSE, NIGHT_EXPRESS, HOLLOW_ORBIT, PAPER_FOXES)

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
