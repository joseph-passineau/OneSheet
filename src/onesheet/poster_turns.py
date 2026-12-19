"""Take turns between the posters of the playing title."""

from __future__ import annotations

from datetime import datetime, timedelta

from onesheet.elapsed import added_time
from onesheet.settings import PlayingSettings
from onesheet.titles import Title, TitleKind


class PosterTurns:
    """Start a title with its main poster and change it on a schedule."""

    def __init__(self) -> None:
        self._title: tuple[TitleKind, int] | None = None
        self._elapsed = timedelta(0)
        self._last_update: datetime | None = None

    def forget(self) -> None:
        """Forget the title so its next play starts from the first poster."""
        self._title = None
        self._elapsed = timedelta(0)
        self._last_update = None

    def _advance(self, key: tuple[TitleKind, int], now: datetime) -> None:
        if key != self._title or self._last_update is None:
            self._title = key
            self._elapsed = timedelta(0)
            self._last_update = now
            return
        self._elapsed += added_time(self._last_update, now)
        self._last_update = now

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
        self._advance((title.kind, title.tmdb_id), now)
        paths = self._paths(title, settings)
        if not paths:
            return None
        if len(paths) == 1:
            return paths[0]
        interval = minute * settings.minutes_per_poster
        return paths[int(self._elapsed // interval) % len(paths)]
