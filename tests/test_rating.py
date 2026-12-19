"""Tests for mapping certifications and applying the rating limit."""

from __future__ import annotations

import pytest

from onesheet.rating import RatingLevel, is_allowed, rating_level
from onesheet.settings import RatingLimit

KNOWN_CERTIFICATIONS = [
    ("G", RatingLevel.G),
    ("C", RatingLevel.G),
    ("C8", RatingLevel.G),
    ("TV-Y", RatingLevel.G),
    ("TV-Y7", RatingLevel.G),
    ("TV-G", RatingLevel.G),
    ("PG", RatingLevel.PG),
    ("TV-PG", RatingLevel.PG),
    ("14A", RatingLevel.PG13),
    ("14+", RatingLevel.PG13),
    ("PG-13", RatingLevel.PG13),
    ("TV-14", RatingLevel.PG13),
    ("18A", RatingLevel.R),
    ("R", RatingLevel.R),
    ("18+", RatingLevel.R),
    ("TV-MA", RatingLevel.R),
    ("A", RatingLevel.ABOVE_R),
    ("NC-17", RatingLevel.ABOVE_R),
]


@pytest.mark.parametrize(("certification", "expected"), KNOWN_CERTIFICATIONS)
def test_every_table_entry_maps_to_its_level(certification: str, expected: RatingLevel) -> None:
    assert rating_level(certification) is expected


def test_capitals_and_spaces_around_the_text_are_ignored() -> None:
    assert rating_level("  pg  ") is RatingLevel.PG
    assert rating_level("tv-14") is RatingLevel.PG13
    assert rating_level("\t18a\n") is RatingLevel.R


@pytest.mark.parametrize(
    "text",
    ["", "   ", "N/A", "NR", "E", "Exempt", "PG13", "13+", "18", "12A", "Unknown"],
)
def test_unknown_and_empty_text_has_no_level(text: str) -> None:
    assert rating_level(text) is None


def test_no_certification_has_no_level() -> None:
    assert rating_level(None) is None


@pytest.mark.parametrize(
    ("limit", "allowed", "refused"),
    [
        (RatingLimit.G, "G", "PG"),
        (RatingLimit.PG, "G", "PG-13"),
        (RatingLimit.PG13, "PG", "R"),
        (RatingLimit.R, "PG-13", "NC-17"),
    ],
)
def test_each_limit_allows_the_level_below_and_refuses_the_one_above(
    limit: RatingLimit, allowed: str, refused: str
) -> None:
    assert is_allowed(allowed, limit)
    assert not is_allowed(refused, limit)


def test_each_limit_allows_its_own_level() -> None:
    assert is_allowed("G", RatingLimit.G)
    assert is_allowed("PG", RatingLimit.PG)
    assert is_allowed("14+", RatingLimit.PG13)
    assert is_allowed("TV-MA", RatingLimit.R)


def test_any_allows_everything_including_unrated() -> None:
    for certification in ("G", "NC-17", "A", "Exempt", "", None):
        assert is_allowed(certification, RatingLimit.ANY)


@pytest.mark.parametrize("limit", [RatingLimit.G, RatingLimit.PG, RatingLimit.PG13, RatingLimit.R])
def test_limits_hide_unrated_titles(limit: RatingLimit) -> None:
    for certification in (None, "", "NR", "E", "unknown"):
        assert not is_allowed(certification, limit)
