"""Format times, durations and progress for the display."""

from __future__ import annotations

import math
from datetime import UTC, datetime, time, timedelta

SECONDS_PER_MINUTE = 60
MINUTES_PER_HOUR = 60
HOURS_IN_HALF_DAY = 12
PERCENT = 100.0


def _format_minutes(total_minutes: int) -> str:
    if total_minutes < MINUTES_PER_HOUR:
        return f"{total_minutes} min"
    hours, minutes = divmod(total_minutes, MINUTES_PER_HOUR)
    if minutes == 0:
        return f"{hours} h"
    return f"{hours} h {minutes}"


def format_runtime(duration: timedelta) -> str:
    """Format a title's runtime, such as 47 min, 2 h or 2 h 12."""
    minutes = max(0, round(duration.total_seconds() / SECONDS_PER_MINUTE))
    return _format_minutes(minutes)


def format_time_left(remaining: timedelta) -> str:
    """Format the time left, rounding minutes up so it never says 0 early."""
    seconds = remaining.total_seconds()
    minutes = 0 if seconds <= 0 else math.ceil(seconds / SECONDS_PER_MINUTE)
    return _format_minutes(minutes)


def format_time(value: datetime, now: datetime) -> str:
    """Format a time as 9:42 PM in the time zone of now."""
    local = value.astimezone(UTC).astimezone(now.tzinfo)
    hour = local.hour % HOURS_IN_HALF_DAY or HOURS_IN_HALF_DAY
    suffix = "AM" if local.hour < HOURS_IN_HALF_DAY else "PM"
    return f"{hour}:{local.minute:02d} {suffix}"


def format_time_of_day(value: time) -> str:
    """Format a time of day as 11 PM or 7:30 AM."""
    hour = value.hour % HOURS_IN_HALF_DAY or HOURS_IN_HALF_DAY
    suffix = "AM" if value.hour < HOURS_IN_HALF_DAY else "PM"
    if value.minute == 0:
        return f"{hour} {suffix}"
    return f"{hour}:{value.minute:02d} {suffix}"


def format_duration_words(minutes: int) -> str:
    """Format whole hours and minutes in words, such as 2 hours or 30 minutes."""
    if minutes >= MINUTES_PER_HOUR and minutes % MINUTES_PER_HOUR == 0:
        hours = minutes // MINUTES_PER_HOUR
        return "1 hour" if hours == 1 else f"{hours} hours"
    return f"{minutes} minutes"


def progress_percent(position: timedelta | None, duration: timedelta | None) -> int | None:
    """Return progress from 0 to 100 when both position and duration are known."""
    if position is None or duration is None or duration <= timedelta(0):
        return None
    fraction = position.total_seconds() / duration.total_seconds()
    percent = round(fraction * PERCENT)
    return max(0, min(int(PERCENT), int(percent)))
