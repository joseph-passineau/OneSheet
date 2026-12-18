"""Parts shared by the display and companion views."""

from __future__ import annotations

from collections.abc import Callable

PosterUrl = Callable[[str, str], str]

SEPARATOR = " \u00b7 "
DEFAULT_PLAYER = "A player"
