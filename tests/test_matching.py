"""Tests for matching reported titles to catalog titles."""

from __future__ import annotations

import logging
from datetime import timedelta

import pytest

from onesheet.matching import MAX_CANDIDATES, MAX_SUGGESTIONS, MatchReason, find_match
from onesheet.playback import ReportedTitle
from onesheet.titles import Candidate, Title, TitleKind
from onesheet.tmdb import CatalogError

REMAKE_ID = 2
MOVIE_AND_TV = 2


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


@pytest.mark.parametrize(
    ("reported_name", "candidate_name"),
    [
        ("L'Étoile du Nord", "L Etoile du Nord"),
        ("Foxes & Friends", "Foxes and Friends"),
        ("Night-Express!", "Night Express"),
    ],
)
def test_names_match_after_normalizing_accents_punctuation_and_ampersand(
    reported_name: str, candidate_name: str
) -> None:
    candidate = make_candidate(name=candidate_name)
    title = make_title(name=candidate_name)
    reason, matched = find_one(
        ReportedTitle(name=reported_name, kind=TitleKind.MOVIE),
        {(TitleKind.MOVIE, 1): title},
        [candidate],
    )
    assert reason is MatchReason.MATCHED
    assert matched == title


@pytest.mark.parametrize("reported_name", ["Le Dernier Phare", "The Last Lighthouse"])
def test_french_name_or_original_english_name_matches(reported_name: str) -> None:
    candidate = make_candidate(name="Le Dernier Phare", original="The Last Lighthouse")
    title = make_title(name="Le Dernier Phare")
    result = find_match(
        ReportedTitle(name=reported_name, kind=TitleKind.MOVIE),
        None,
        FakeCatalog([candidate], {(TitleKind.MOVIE, 1): title}),
    )
    assert result.reason is MatchReason.MATCHED
    assert result.title == title
    assert result.suggestions == []


def test_remake_is_settled_by_the_year() -> None:
    old = make_candidate(tmdb_id=1, name="The Last Lighthouse", year=1990)
    new = make_candidate(tmdb_id=2, name="The Last Lighthouse", year=2024)
    details = {(TitleKind.MOVIE, 2): make_title(tmdb_id=2, name="The Last Lighthouse", year=2024)}
    reason, title = find_one(
        ReportedTitle(name="The Last Lighthouse", kind=TitleKind.MOVIE, year=2024),
        details,
        [old, new],
    )
    assert reason is MatchReason.MATCHED
    assert title is not None
    assert title.tmdb_id == REMAKE_ID


def test_remake_is_settled_by_the_duration() -> None:
    first = make_candidate(tmdb_id=1, name="The Last Lighthouse")
    second = make_candidate(tmdb_id=2, name="The Last Lighthouse")
    details = {
        (TitleKind.MOVIE, 1): make_title(tmdb_id=1, runtime=timedelta(minutes=100)),
        (TitleKind.MOVIE, 2): make_title(tmdb_id=2, runtime=timedelta(minutes=140)),
    }
    reason, title = find_one(
        ReportedTitle(name="The Last Lighthouse", kind=TitleKind.MOVIE),
        details,
        [first, second],
        timedelta(minutes=102),
    )
    assert reason is MatchReason.MATCHED
    assert title is not None
    assert title.tmdb_id == 1


def test_remake_that_cannot_be_settled_is_ambiguous() -> None:
    first = make_candidate(tmdb_id=1, name="The Last Lighthouse")
    second = make_candidate(tmdb_id=2, name="The Last Lighthouse")
    details = {
        (TitleKind.MOVIE, 1): make_title(tmdb_id=1, runtime=timedelta(minutes=100)),
        (TitleKind.MOVIE, 2): make_title(tmdb_id=2, runtime=timedelta(minutes=100)),
    }
    result = find_match(
        ReportedTitle(name="The Last Lighthouse", kind=TitleKind.MOVIE),
        timedelta(minutes=101),
        FakeCatalog([first, second], details),
    )
    assert result.reason is MatchReason.AMBIGUOUS
    assert result.title is None
    assert [candidate.tmdb_id for candidate in result.suggestions] == [1, 2]


def test_movie_and_tv_show_with_the_same_name() -> None:
    movie = make_candidate(TitleKind.MOVIE, 1, "Hollow Orbit")
    show = make_candidate(TitleKind.TV, 2, "Hollow Orbit")
    details = {
        (TitleKind.MOVIE, 1): make_title(TitleKind.MOVIE, 1, "Hollow Orbit"),
        (TitleKind.TV, 2): make_title(TitleKind.TV, 2, "Hollow Orbit"),
    }
    catalog = FakeCatalog([movie, show], details)
    unknown_kind = find_match(ReportedTitle(name="Hollow Orbit"), None, catalog)
    assert unknown_kind.reason is MatchReason.AMBIGUOUS
    assert unknown_kind.title is None
    assert len(unknown_kind.candidates) == MOVIE_AND_TV

    known_kind = find_match(ReportedTitle(name="Hollow Orbit", kind=TitleKind.TV), None, catalog)
    assert known_kind.reason is MatchReason.MATCHED
    assert known_kind.title == details[(TitleKind.TV, 2)]


def test_a_trailer_duration_is_rejected() -> None:
    candidate = make_candidate(name="Night Express")
    title = make_title(name="Night Express", runtime=timedelta(minutes=120))
    result = find_match(
        ReportedTitle(name="Night Express", kind=TitleKind.MOVIE),
        timedelta(minutes=2),
        FakeCatalog([candidate], {(TitleKind.MOVIE, 1): title}),
    )
    assert result.reason is MatchReason.DURATION_MISMATCH
    assert result.title is None
    assert result.suggestions == [candidate]


def test_suggestions_offer_a_slightly_different_name() -> None:
    near = make_candidate(tmdb_id=3, name="The Last Light")
    result = find_match(
        ReportedTitle(name="The Last Lighthouse", kind=TitleKind.MOVIE),
        None,
        FakeCatalog([near]),
    )
    assert result.reason is MatchReason.NO_MATCH
    assert result.title is None
    assert result.candidates == []
    assert result.suggestions == [near]


def test_suggestions_put_exact_names_first_and_limit_to_five() -> None:
    near = [
        make_candidate(tmdb_id=10 + index, name=f"Night Expresses {index}") for index in range(4)
    ]
    exact = make_candidate(tmdb_id=1, name="Night Express", year=1990)
    result = find_match(
        ReportedTitle(name="Night Express", kind=TitleKind.MOVIE, year=2024),
        None,
        FakeCatalog([*near, exact]),
    )
    assert result.reason is MatchReason.NO_MATCH
    assert [c.name for c in result.suggestions] == [
        "Night Express",
        "Night Expresses 0",
        "Night Expresses 1",
        "Night Expresses 2",
        "Night Expresses 3",
    ]
    assert len(result.suggestions) == MAX_SUGGESTIONS


def test_more_than_ten_candidates_stop_as_ambiguous_before_details() -> None:
    candidates = [
        make_candidate(tmdb_id=index, name="The Last Lighthouse")
        for index in range(1, MAX_CANDIDATES + 2)
    ]
    result = find_match(
        ReportedTitle(name="The Last Lighthouse", kind=TitleKind.MOVIE),
        None,
        FakeCatalog(candidates),
    )
    assert result.reason is MatchReason.AMBIGUOUS
    assert result.title is None
    assert len(result.candidates) == MAX_CANDIDATES + 1
    assert len(result.suggestions) == MAX_SUGGESTIONS


@pytest.mark.parametrize(("search_error", "details_error"), [(True, False), (False, True)])
def test_catalog_errors_return_catalog_error_without_suggestions(
    search_error: bool, details_error: bool
) -> None:
    candidate = make_candidate()
    title = make_title()
    result = find_match(
        ReportedTitle(name="The Last Lighthouse", kind=TitleKind.MOVIE),
        None,
        FakeCatalog(
            [candidate],
            {(TitleKind.MOVIE, 1): title},
            search_error=search_error,
            details_error=details_error,
        ),
    )
    assert result.reason is MatchReason.CATALOG_ERROR
    assert result.title is None
    assert result.candidates == []
    assert result.suggestions == []


def test_each_match_result_is_logged_once(caplog: pytest.LogCaptureFixture) -> None:
    candidate = make_candidate()
    title = make_title()
    caplog.set_level(logging.INFO, logger="onesheet.matching")
    find_match(
        ReportedTitle(name="The Last Lighthouse", kind=TitleKind.MOVIE),
        None,
        FakeCatalog([candidate], {(TitleKind.MOVIE, 1): title}),
    )
    records = [record for record in caplog.records if record.name == "onesheet.matching"]
    assert len(records) == 1
    message = records[0].getMessage()
    assert "The Last Lighthouse" in message
    assert "matched" in message
    assert "candidate" in message or "Candidate" in message
