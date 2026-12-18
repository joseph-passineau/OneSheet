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
