"""Take turns between the posters of the playing title."""

from __future__ import annotations

from datetime import datetime, timedelta

from onesheet.settings import PlayingSettings
from onesheet.titles import Title, TitleKind


class PosterTurns:
    """Start a title with its main poster and change it on a schedule."""

    def __init__(self) -> None:
        self._title: tuple[TitleKind, int] | None = None
        self._started_at: datetime | None = None

    def _paths(self, title: Title, settings: PlayingSettings) -> tuple[str, ...]:
        if title.poster_path is None:
            return ()
        if not settings.other_posters:
            return (title.poster_path,)
        return (title.poster_path, *title.other_poster_paths)

    def current(
        self,
        title: Title,
        settings: PlayingSettings,
        now: datetime,
        minute: timedelta = timedelta(minutes=1),
    ) -> str | None:
        """Return the poster path for now, keeping its turn across pauses."""
        key = (title.kind, title.tmdb_id)
        if key != self._title or self._started_at is None:
            self._title = key
            self._started_at = now
        paths = self._paths(title, settings)
        if not paths:
            return None
        if len(paths) == 1:
            return paths[0]
        elapsed = now - self._started_at
        if elapsed <= timedelta(0):
            return paths[0]
        interval = minute * settings.minutes_per_poster
        return paths[int(elapsed // interval) % len(paths)]
