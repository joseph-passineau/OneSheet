"""Tests for reading values from Cast messages."""

from __future__ import annotations

from datetime import timedelta

from onesheet.cast_messages import seconds
from onesheet.dates import year_from_date

SAMPLE_YEAR = 2024


def test_seconds_rejects_overflowing_and_over_seven_day_values() -> None:
    assert seconds(1e300) is None
    assert seconds(10**400) is None
    assert seconds(1e12) is None
    assert seconds(float("nan")) is None
    assert seconds(float("inf")) is None
    assert seconds(7 * 24 * 60 * 60) == timedelta(days=7)
    assert seconds(7 * 24 * 60 * 60 + 1) is None


def test_year_from_date_ignores_non_ascii_digits() -> None:
    assert year_from_date("\u00b2\u2070\u00b2\u2070") is None
    assert year_from_date("2024-05-03") == SAMPLE_YEAR
