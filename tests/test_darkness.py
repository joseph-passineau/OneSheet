"""Tests for the dark screen rules."""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
from typing import Literal

import pytest

from onesheet.darkness import Darkness, DarkReason
from onesheet.settings import ProtectionSettings

START = datetime(2026, 12, 19, 20, 0, tzinfo=UTC)
SECOND = timedelta(seconds=1)


def _dark_after(
    minutes: Literal[30, 120, 360] | None, *, night: bool = False
) -> ProtectionSettings:
    return ProtectionSettings(night=night, dark_after_minutes=minutes)


def _walk(darkness: Darkness, playing: bool, start: datetime, duration: timedelta) -> datetime:
    seconds = int(duration.total_seconds())
    for offset in range(1, seconds + 1):
        darkness.update(playing, start + SECOND * offset)
    return start + SECOND * seconds


@pytest.mark.parametrize(
    ("settings", "now", "expected"),
    [
        (ProtectionSettings(), datetime(2026, 12, 19, 22, 59), None),
        (ProtectionSettings(), datetime(2026, 12, 19, 23, 0), DarkReason.NIGHT),
        (ProtectionSettings(), datetime(2026, 12, 20, 6, 59), DarkReason.NIGHT),
        (ProtectionSettings(), datetime(2026, 12, 20, 7, 0), None),
        (
            ProtectionSettings(night_from=time(1, 0), night_to=time(5, 0)),
            datetime(2026, 12, 20, 0, 59),
            None,
        ),
        (
            ProtectionSettings(night_from=time(1, 0), night_to=time(5, 0)),
            datetime(2026, 12, 20, 1, 0),
            DarkReason.NIGHT,
        ),
        (
            ProtectionSettings(night_from=time(1, 0), night_to=time(5, 0)),
            datetime(2026, 12, 20, 4, 59),
            DarkReason.NIGHT,
        ),
        (
            ProtectionSettings(night_from=time(1, 0), night_to=time(5, 0)),
            datetime(2026, 12, 20, 5, 0),
            None,
        ),
        (
            ProtectionSettings(night_from=time(1, 0), night_to=time(5, 0)),
            datetime(2026, 12, 20, 23, 0),
            None,
        ),
        (
            ProtectionSettings(night=False),
            datetime(2026, 12, 19, 23, 30),
            None,
        ),
    ],
)
def test_night_hours_include_the_start_and_exclude_the_end(
    settings: ProtectionSettings,
    now: datetime,
    expected: DarkReason | None,
) -> None:
    darkness = Darkness()
    darkness.update(False, now)
    assert darkness.reason(settings, now) is expected


def test_quiet_limit_is_reached_at_the_minute_and_not_before() -> None:
    settings = _dark_after(120)
    darkness = Darkness()
    darkness.update(False, START)
    end = start = START
    before = _walk(darkness, False, start, timedelta(hours=1, minutes=59, seconds=59))
    assert darkness.reason(settings, before) is None
    start = before
    at_limit = _walk(darkness, False, start, SECOND)
    assert at_limit == end + timedelta(hours=2)
    assert darkness.reason(settings, at_limit) is DarkReason.QUIET


def test_setting_no_dark_after_never_goes_dark_for_being_quiet() -> None:
    settings = _dark_after(None)
    darkness = Darkness()
    darkness.update(False, START)
    after = _walk(darkness, False, START, timedelta(hours=12))
    assert darkness.reason(settings, after) is None


def test_time_jump_adds_at_most_five_seconds() -> None:
    settings = _dark_after(30)
    darkness = Darkness()
    darkness.update(False, START)
    jumped = START.replace(year=2029)
    darkness.update(False, jumped)
    assert darkness.reason(settings, jumped) is None


def test_playing_is_never_dark_and_quiet_starts_when_the_title_ends() -> None:
    settings = ProtectionSettings(night=True, dark_after_minutes=120)
    darkness = Darkness()
    at_night = datetime(2026, 12, 19, 23, 30)
    darkness.update(True, at_night)
    assert darkness.reason(settings, at_night) is None
    darkness.update(False, at_night + SECOND)
    assert darkness.reason(settings, at_night + SECOND) is DarkReason.NIGHT
    daytime = ProtectionSettings(night=False, dark_after_minutes=30)
    darkness = Darkness()
    darkness.update(True, START)
    end = _walk(darkness, True, START, timedelta(hours=3))
    assert darkness.reason(daytime, end) is None
    darkness.update(False, end)
    assert darkness.reason(daytime, end) is None
    after = _walk(darkness, False, end, timedelta(minutes=29, seconds=59))
    assert darkness.reason(daytime, after) is None
    later = _walk(darkness, False, after, SECOND)
    assert darkness.reason(daytime, later) is DarkReason.QUIET


def test_light_up_lasts_thirty_minutes_and_starts_over() -> None:
    settings = ProtectionSettings(night=False, dark_after_minutes=30)
    darkness = Darkness()
    darkness.update(False, START)
    dark_at = _walk(darkness, False, START, timedelta(minutes=30))
    assert darkness.reason(settings, dark_at) is DarkReason.QUIET

    darkness.light_up()
    assert darkness.reason(settings, dark_at) is None
    almost = _walk(darkness, False, dark_at, timedelta(minutes=29, seconds=59))
    assert darkness.reason(settings, almost) is None
    dark_again = _walk(darkness, False, almost, SECOND)
    assert darkness.reason(settings, dark_again) is DarkReason.QUIET

    darkness.light_up()
    _walk(darkness, False, dark_again, timedelta(minutes=20))
    darkness.light_up()
    extended = _walk(darkness, False, dark_again + timedelta(minutes=20), timedelta(minutes=29))
    assert darkness.reason(settings, extended) is None
    final = _walk(darkness, False, extended, timedelta(minutes=1))
    assert darkness.reason(settings, final) is DarkReason.QUIET


def test_a_title_that_starts_ends_light_up() -> None:
    settings = ProtectionSettings(night=False, dark_after_minutes=30)
    darkness = Darkness()
    darkness.update(False, START)
    dark_at = _walk(darkness, False, START, timedelta(minutes=30))
    darkness.light_up()
    assert darkness.reason(settings, dark_at) is None
    darkness.update(True, dark_at + SECOND)
    assert darkness.reason(settings, dark_at + SECOND) is None
    end = dark_at + 2 * SECOND
    darkness.update(False, end)
    assert darkness.reason(settings, end) is None
    after = _walk(darkness, False, end, timedelta(minutes=29, seconds=59))
    assert darkness.reason(settings, after) is None
    later = _walk(darkness, False, after, SECOND)
    assert darkness.reason(settings, later) is DarkReason.QUIET


def test_a_title_that_starts_ends_light_up_even_at_night() -> None:
    settings = ProtectionSettings(night=True, dark_after_minutes=30)
    darkness = Darkness()
    night = datetime(2026, 12, 19, 23, 30)
    darkness.update(False, night)
    darkness.light_up()
    assert darkness.reason(settings, night) is None
    darkness.update(True, night + SECOND)
    assert darkness.reason(settings, night + SECOND) is None
    end = night + 2 * SECOND
    darkness.update(False, end)
    assert darkness.reason(settings, end) is DarkReason.NIGHT


def test_a_change_of_settings_applies_without_restarting_the_count() -> None:
    darkness = Darkness()
    darkness.update(False, START)
    after_hour = _walk(darkness, False, START, timedelta(hours=1))
    assert darkness.reason(_dark_after(120), after_hour) is None
    assert darkness.reason(_dark_after(30), after_hour) is DarkReason.QUIET
    assert darkness.reason(_dark_after(120), after_hour) is None
    after_two = _walk(darkness, False, after_hour, timedelta(hours=1))
    assert darkness.reason(_dark_after(120), after_two) is DarkReason.QUIET


def test_an_evening_film_idle_dark_light_up_dark_film_and_night() -> None:
    settings = ProtectionSettings(
        night=True,
        night_from=time(23, 0),
        night_to=time(7, 0),
        dark_after_minutes=120,
    )
    darkness = Darkness()
    start = datetime(2026, 12, 19, 19, 0)
    darkness.update(True, start)
    end_film = _walk(darkness, True, start, timedelta(minutes=90))
    assert darkness.reason(settings, end_film) is None

    darkness.update(False, end_film)
    idle_until = _walk(darkness, False, end_film, timedelta(minutes=119))
    assert darkness.reason(settings, idle_until) is None
    dark = _walk(darkness, False, idle_until, timedelta(minutes=1))
    assert dark == datetime(2026, 12, 19, 22, 30)
    assert darkness.reason(settings, dark) is DarkReason.QUIET

    darkness.light_up()
    lit_until = _walk(darkness, False, dark, timedelta(minutes=30))
    assert darkness.reason(settings, lit_until) is DarkReason.NIGHT
    darkness.light_up()
    assert darkness.reason(settings, lit_until) is None
    after_light = _walk(darkness, False, lit_until, timedelta(minutes=30))
    assert darkness.reason(settings, after_light) is DarkReason.NIGHT

    film_start = after_light + timedelta(minutes=1)
    darkness.update(True, film_start)
    assert darkness.reason(settings, film_start) is None
    film_end = _walk(darkness, True, film_start, timedelta(minutes=30))
    assert darkness.reason(settings, film_end) is None
    darkness.update(False, film_end)
    assert darkness.reason(settings, film_end) is DarkReason.NIGHT
