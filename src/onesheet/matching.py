"""Match a reported title to at most one catalog title."""

from __future__ import annotations

import logging
import unicodedata
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum

from onesheet.playback import ReportedTitle
from onesheet.titles import Candidate, Title, TitleKind
from onesheet.tmdb import Catalog
from onesheet.tmdb_parsing import CatalogError

MAX_CANDIDATES = 10
MAX_SUGGESTIONS = 5
YEAR_TOLERANCE = 1
DURATION_TOLERANCE = timedelta(minutes=10)
COMBINING_MARK_START = 0x0300
COMBINING_MARK_END = 0x036F

_LOGGER = logging.getLogger(__name__)


class MatchReason(StrEnum):
    """Why matching ended with or without a title."""

    MATCHED = "matched"
    NO_MATCH = "no_match"
    AMBIGUOUS = "ambiguous"
    DURATION_MISMATCH = "duration_mismatch"
    CATALOG_ERROR = "catalog_error"


@dataclass(frozen=True)
class MatchResult:
    """The outcome of matching one reported title."""

    title: Title | None
    reason: MatchReason
    candidates: list[Candidate]
    suggestions: list[Candidate]
    error: str | None = None


def _normalize_name(name: str) -> str:
    decomposed = unicodedata.normalize("NFKD", name)
    without_accents = "".join(
        ch for ch in decomposed if not COMBINING_MARK_START <= ord(ch) <= COMBINING_MARK_END
    )
    recomposed = unicodedata.normalize("NFC", without_accents)
    mapped = "".join(
        " and " if ch == "&" else " " if unicodedata.category(ch).startswith("P") else ch
        for ch in recomposed
    )
    folded = mapped.casefold().replace("œ", "oe").replace("æ", "ae")
    return " ".join(folded.split())


def _name_matches(candidate: Candidate, normalized_name: str) -> bool:
    return (
        _normalize_name(candidate.name) == normalized_name
        or _normalize_name(candidate.original_name) == normalized_name
    )


def merge_same_title(candidates: list[Candidate]) -> list[Candidate]:
    merged: list[Candidate] = []
    seen: set[tuple[TitleKind, int]] = set()
    for candidate in candidates:
        key = (candidate.kind, candidate.tmdb_id)
        if key not in seen:
            seen.add(key)
            merged.append(candidate)
    return merged


def _filter_by_year(candidates: list[Candidate], year: int | None) -> list[Candidate]:
    if year is None:
        return candidates
    return [
        candidate
        for candidate in candidates
        if candidate.year is None or abs(candidate.year - year) <= YEAR_TOLERANCE
    ]


def _different_titles(search_results: list[Candidate], normalized_name: str) -> list[Candidate]:
    by_key: dict[tuple[TitleKind, int], Candidate] = {}
    for candidate in search_results:
        key = (candidate.kind, candidate.tmdb_id)
        current = by_key.get(key)
        if (
            current is None
            or _name_matches(candidate, normalized_name)
            and not _name_matches(current, normalized_name)
        ):
            by_key[key] = candidate
    return list(by_key.values())


def _suggestions(search_results: list[Candidate], normalized_name: str) -> list[Candidate]:
    distinct = _different_titles(search_results, normalized_name)
    exact = [c for c in distinct if _name_matches(c, normalized_name)]
    near = [c for c in distinct if not _name_matches(c, normalized_name)]
    return (exact + near)[:MAX_SUGGESTIONS]


def _duration_matches(duration: timedelta | None, title: Title) -> bool:
    if title.kind is not TitleKind.MOVIE or duration is None or title.runtime is None:
        return True
    return abs(duration - title.runtime) <= DURATION_TOLERANCE


def _match(
    reported: ReportedTitle,
    duration: timedelta | None,
    catalog: Catalog,
) -> MatchResult:
    normalized_name = _normalize_name(reported.name)
    if not normalized_name:
        return MatchResult(
            title=None,
            reason=MatchReason.NO_MATCH,
            candidates=[],
            suggestions=[],
        )
    search_results = catalog.search(reported.name, reported.kind)
    exact = [c for c in search_results if _name_matches(c, normalized_name)]
    kept = _filter_by_year(merge_same_title(exact), reported.year)

    def no_match_result(reason: MatchReason) -> MatchResult:
        return MatchResult(
            title=None,
            reason=reason,
            candidates=kept,
            suggestions=_suggestions(search_results, normalized_name),
        )

    if not kept:
        return no_match_result(MatchReason.NO_MATCH)
    if len(kept) > MAX_CANDIDATES:
        return no_match_result(MatchReason.AMBIGUOUS)

    titles = [catalog.details(candidate.kind, candidate.tmdb_id) for candidate in kept]
    matching = [title for title in titles if _duration_matches(duration, title)]
    if len(matching) == 1:
        return MatchResult(
            title=matching[0],
            reason=MatchReason.MATCHED,
            candidates=kept,
            suggestions=[],
        )
    if not matching:
        return no_match_result(MatchReason.DURATION_MISMATCH)
    return no_match_result(MatchReason.AMBIGUOUS)


def find_match(
    reported: ReportedTitle,
    duration: timedelta | None,
    catalog: Catalog,
) -> MatchResult:
    """Find one catalog title for what a player reported."""
    try:
        result = _match(reported, duration, catalog)
    except CatalogError as error:
        result = MatchResult(
            title=None,
            reason=MatchReason.CATALOG_ERROR,
            candidates=[],
            suggestions=[],
            error=str(error),
        )
    if result.error is None:
        _LOGGER.info(
            "Match for %r: %s; candidates=%r",
            reported,
            result.reason.value,
            result.candidates,
        )
    else:
        _LOGGER.warning(
            "Match for %r: %s: %s; candidates=%r",
            reported,
            result.reason.value,
            result.error,
            result.candidates,
        )
    return result
