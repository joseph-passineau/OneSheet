"""Map certifications to the one scale used by the rating limit."""

from __future__ import annotations

from enum import StrEnum

from onesheet.settings import RatingLimit


class RatingLevel(StrEnum):
    """The rating levels, from most to least restrictive."""

    G = "G"
    PG = "PG"
    PG13 = "PG13"
    R = "R"
    ABOVE_R = "ABOVE_R"


_LEVEL_BY_CERTIFICATION = {
    "G": RatingLevel.G,
    "C": RatingLevel.G,
    "C8": RatingLevel.G,
    "TV-Y": RatingLevel.G,
    "TV-Y7": RatingLevel.G,
    "TV-G": RatingLevel.G,
    "PG": RatingLevel.PG,
    "TV-PG": RatingLevel.PG,
    "14A": RatingLevel.PG13,
    "14+": RatingLevel.PG13,
    "PG-13": RatingLevel.PG13,
    "TV-14": RatingLevel.PG13,
    "18A": RatingLevel.R,
    "R": RatingLevel.R,
    "18+": RatingLevel.R,
    "TV-MA": RatingLevel.R,
    "A": RatingLevel.ABOVE_R,
    "NC-17": RatingLevel.ABOVE_R,
}

_ORDER = (
    RatingLevel.G,
    RatingLevel.PG,
    RatingLevel.PG13,
    RatingLevel.R,
    RatingLevel.ABOVE_R,
)

_LIMIT_LEVEL = {
    RatingLimit.G: RatingLevel.G,
    RatingLimit.PG: RatingLevel.PG,
    RatingLimit.PG13: RatingLevel.PG13,
    RatingLimit.R: RatingLevel.R,
}


def rating_level(certification: str | None) -> RatingLevel | None:
    """Return the level of a certification, or None when it has no known level."""
    if certification is None:
        return None
    text = certification.strip().upper()
    if not text:
        return None
    return _LEVEL_BY_CERTIFICATION.get(text)


def is_allowed(certification: str | None, limit: RatingLimit) -> bool:
    """Return whether a certification is allowed under the rating limit."""
    if limit == RatingLimit.ANY:
        return True
    level = rating_level(certification)
    if level is None:
        return False
    highest = _LIMIT_LEVEL[RatingLimit(limit)]
    return _ORDER.index(level) <= _ORDER.index(highest)
