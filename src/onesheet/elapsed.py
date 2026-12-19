"""Add up time between updates without trusting a clock jump."""

from __future__ import annotations

from datetime import datetime, timedelta

MAX_ADDED_PER_UPDATE = timedelta(seconds=5)


def added_time(previous: datetime | None, now: datetime) -> timedelta:
    """Return the positive time since the previous update, at most five seconds."""
    if previous is None:
        return timedelta(0)
    since = now - previous
    if since <= timedelta(0):
        return timedelta(0)
    return min(since, MAX_ADDED_PER_UPDATE)
