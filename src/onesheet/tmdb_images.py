"""Read the other poster images TMDB sends with a title."""

from __future__ import annotations

import math
from typing import Any

MIN_POSTER_WIDTH = 1000
MAX_OTHER_POSTERS = 4
DEFAULT_IMAGE_LANGUAGE = "en"


def image_language_code(language: str) -> str:
    """Return the language part TMDB uses for images, without its region."""
    return language.split("-", 1)[0]


def _image_number(value: Any, *, integer: bool) -> float | int | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if not math.isfinite(float(value)):
        return None
    if integer:
        return int(value) if isinstance(value, int) else None
    return float(value)


def _poster_image(item: Any) -> tuple[str, str | None, float, int] | None:
    if not isinstance(item, dict):
        return None
    path = item.get("file_path")
    if not isinstance(path, str) or not path.strip():
        return None
    width = item.get("width")
    if isinstance(width, bool) or not isinstance(width, int) or width < MIN_POSTER_WIDTH:
        return None
    language = item.get("iso_639_1")
    if language is not None and not isinstance(language, str):
        return None
    average = _image_number(item.get("vote_average", 0), integer=False)
    count = _image_number(item.get("vote_count", 0), integer=True)
    if average is None or count is None:
        return None
    return path, language, float(average), int(count)


def _ranked_posters(
    raw_posters: list[Any],
    poster_path: str | None,
    language: str,
) -> list[tuple[float, int, str]]:
    code = image_language_code(language)
    ranked: list[tuple[float, int, str]] = []
    for item in raw_posters:
        parsed = _poster_image(item)
        if parsed is None:
            continue
        path, item_language, average, count = parsed
        if item_language is not None and item_language != code:
            continue
        if path != poster_path:
            ranked.append((average, count, path))
    ranked.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return ranked


def other_poster_paths(
    data: dict[str, Any],
    poster_path: str | None,
    language: str,
) -> tuple[str, ...]:
    """Choose up to four other posters, best rated first."""
    raw_images = data.get("images")
    if not isinstance(raw_images, dict):
        return ()
    raw_posters = raw_images.get("posters")
    if not isinstance(raw_posters, list):
        return ()
    paths: list[str] = []
    for _average, _count, path in _ranked_posters(raw_posters, poster_path, language):
        if path not in paths:
            paths.append(path)
        if len(paths) == MAX_OTHER_POSTERS:
            break
    return tuple(paths)
