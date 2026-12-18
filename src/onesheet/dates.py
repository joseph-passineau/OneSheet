"""Read years and times from date strings."""

from __future__ import annotations

from datetime import UTC, datetime

YEAR_LENGTH = 4


def year_from_date(value: object) -> int | None:
    """Return the year at the start of a date string, or None when unreadable."""
    if not isinstance(value, str):
        return None
    date = value.strip()
    if len(date) >= YEAR_LENGTH and date[:YEAR_LENGTH].isascii() and date[:YEAR_LENGTH].isdigit():
        return int(date[:YEAR_LENGTH])
    return None


def as_utc(value: datetime) -> datetime:
    """Read a timestamp as UTC, treating a naive one as UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def utc_text(value: datetime) -> str:
    """Store a timestamp as ISO text in UTC."""
    return as_utc(value).isoformat()


def parse_utc(value: str) -> datetime:
    """Read a timestamp stored as ISO text in UTC."""
    return as_utc(datetime.fromisoformat(value))
