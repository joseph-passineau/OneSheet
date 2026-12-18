"""Shared helpers for reading Cast message shapes."""

from __future__ import annotations

import math
from datetime import timedelta
from typing import Any, cast

YEAR_LENGTH = 4
MAX_DURATION = timedelta(days=7)


def as_dict(value: object) -> dict[str, Any] | None:
    """Return value as a dict, or None when it is not one."""
    if isinstance(value, dict):
        return cast(dict[str, Any], value)
    return None


def media_for_item(item: dict[str, Any]) -> dict[str, Any] | None:
    """Return the media of a status item, falling back to extendedStatus."""
    media = as_dict(item.get("media"))
    if media:
        return media
    extended = as_dict(item.get("extendedStatus"))
    if extended is None:
        return None
    extended_media = as_dict(extended.get("media"))
    return extended_media or None


def text(value: object) -> str | None:
    """Return non-blank text, or None when missing or the wrong type."""
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def whole_number(value: object) -> int | None:
    """Return a non-negative integer, ignoring booleans and other types."""
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None


def seconds(value: object) -> timedelta | None:
    """Return a non-negative duration in seconds, or None when invalid."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        numeric = float(value)
    except OverflowError:
        return None
    if not math.isfinite(numeric) or numeric < 0 or numeric > MAX_DURATION.total_seconds():
        return None
    return timedelta(seconds=numeric)


def identifier(value: object) -> str | None:
    """Return a Cast media identifier as text, or None when invalid."""
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        return value or None
    if isinstance(value, int):
        return str(value)
    return None


def year_from_date(value: object) -> int | None:
    """Return the year at the start of a Cast date string."""
    if not isinstance(value, str):
        return None
    date = value.strip()
    if len(date) >= YEAR_LENGTH and date[:YEAR_LENGTH].isascii() and date[:YEAR_LENGTH].isdigit():
        return int(date[:YEAR_LENGTH])
    return None
