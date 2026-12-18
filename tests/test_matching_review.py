"""Regression tests from the epic 02 review for matching."""

from __future__ import annotations

from test_matching import FakeCatalog, make_candidate, make_title

from onesheet.matching import MatchReason, find_match
from onesheet.playback import ReportedTitle
from onesheet.titles import TitleKind


def test_punctuation_only_reported_name_matches_nothing() -> None:
    candidate = make_candidate(name="?!")
    title = make_title(name="?!")
    result = find_match(
        ReportedTitle(name="...", kind=TitleKind.MOVIE),
        None,
        FakeCatalog([candidate], {(TitleKind.MOVIE, 1): title}),
    )
    assert result.reason is MatchReason.NO_MATCH
    assert result.title is None
    assert result.candidates == []


def test_voiced_and_unvoiced_katakana_do_not_match() -> None:
    candidate = make_candidate(name="\u30ab")
    title = make_title(name="\u30ab")
    result = find_match(
        ReportedTitle(name="\u30ac", kind=TitleKind.MOVIE),
        None,
        FakeCatalog([candidate], {(TitleKind.MOVIE, 1): title}),
    )
    assert result.reason is MatchReason.NO_MATCH
    assert result.title is None

    same = make_candidate(name="\u30ac")
    same_title = make_title(name="\u30ac")
    matched = find_match(
        ReportedTitle(name="\u30ac", kind=TitleKind.MOVIE),
        None,
        FakeCatalog([same], {(TitleKind.MOVIE, 1): same_title}),
    )
    assert matched.reason is MatchReason.MATCHED
    assert matched.title == same_title


def test_latin_accents_still_match() -> None:
    candidate = make_candidate(name="Amelie")
    title = make_title(name="Amelie")
    result = find_match(
        ReportedTitle(name="Amélie", kind=TitleKind.MOVIE),
        None,
        FakeCatalog([candidate], {(TitleKind.MOVIE, 1): title}),
    )
    assert result.reason is MatchReason.MATCHED
    assert result.title == title
