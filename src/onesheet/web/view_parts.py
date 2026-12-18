"""Parts shared by the display and companion views."""

from __future__ import annotations

from collections.abc import Callable

PosterUrl = Callable[[str, str], str]

SEPARATOR = " \u00b7 "
DEFAULT_PLAYER = "A player"
MOVIE_LABEL = "Movie"
TV_LABEL = "TV show"


def poster_link(poster_url: PosterUrl, path: str | None, size: str) -> str | None:
    """Build a poster address when the path is present."""
    if path is None or not path.strip():
        return None
    return poster_url(path.strip(), size)
