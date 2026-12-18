"""Read years from date strings."""

from __future__ import annotations

YEAR_LENGTH = 4


def year_from_date(value: object) -> int | None:
    """Return the year at the start of a date string, or None when unreadable."""
    if not isinstance(value, str):
        return None
    date = value.strip()
    if len(date) >= YEAR_LENGTH and date[:YEAR_LENGTH].isascii() and date[:YEAR_LENGTH].isdigit():
        return int(date[:YEAR_LENGTH])
    return None
