"""Tests for the computer's local time zone."""

from __future__ import annotations

from datetime import UTC, datetime

from onesheet.system_time import SystemTimeZone, local_clock

SAMPLE_LOCAL = datetime(2026, 12, 20, 20, 0)
SAMPLE_UTC = datetime(2026, 7, 1, 12, 0, tzinfo=UTC)
CLOCK_TOLERANCE_SECONDS = 5.0


def test_offset_matches_the_computer_for_that_date() -> None:
    zone = SystemTimeZone()
    expected = SAMPLE_LOCAL.astimezone().utcoffset()
    assert zone.utcoffset(SAMPLE_LOCAL) == expected
    assert zone.tzname(SAMPLE_LOCAL) == SAMPLE_LOCAL.astimezone().tzname()


def test_now_with_the_zone_is_aware_and_agrees_with_local_time() -> None:
    zone = SystemTimeZone()
    current = datetime.now(zone)
    assert current.tzinfo is zone
    difference = current.astimezone(UTC) - datetime.now(UTC)
    assert abs(difference.total_seconds()) < CLOCK_TOLERANCE_SECONDS


def test_local_clock_returns_aware_local_time() -> None:
    value = local_clock()
    assert value.tzinfo is not None
    assert (
        abs((value.astimezone(UTC) - datetime.now(UTC)).total_seconds()) < CLOCK_TOLERANCE_SECONDS
    )


def test_fromutc_converts_a_utc_instant_to_local_fields() -> None:
    zone = SystemTimeZone()
    aware = SAMPLE_UTC.replace(tzinfo=zone)
    converted = zone.fromutc(aware)
    expected = SAMPLE_UTC.astimezone()
    assert converted.replace(tzinfo=None) == expected.replace(tzinfo=None)
    assert converted.utcoffset() == expected.utcoffset()
