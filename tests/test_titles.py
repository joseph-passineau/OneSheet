"""Tests for shared title types."""

from __future__ import annotations

from datetime import timedelta

from onesheet.titles import Candidate, Title, TitleKind


def test_candidate_keeps_optional_fields_empty() -> None:
    candidate = Candidate(
        kind=TitleKind.MOVIE,
        tmdb_id=1,
        name="The Last Lighthouse",
        original_name="The Last Lighthouse",
    )
    assert candidate.year is None
    assert candidate.poster_path is None


def test_title_fields_are_frozen() -> None:
    title = Title(
        kind=TitleKind.TV,
        tmdb_id=2,
        name="Hollow Orbit",
        year=2024,
        runtime=timedelta(minutes=42),
        certification="14+",
        poster_path="/hollow-orbit.svg",
    )
    assert title.kind is TitleKind.TV
    assert title.runtime == timedelta(minutes=42)
    assert title.certification == "14+"
