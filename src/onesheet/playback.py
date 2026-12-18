"""What one player is doing right now."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from onesheet.titles import TitleKind


class PlaybackState(StrEnum):
    """Whether playback is running or paused."""

    PLAYING = "playing"
    PAUSED = "paused"


@dataclass(frozen=True)
class ReportedTitle:
    """What a player said is playing."""

    name: str
    kind: TitleKind | None = None
    year: int | None = None
    season: int | None = None
    episode: int | None = None


@dataclass(frozen=True)
class Playback:
    """The playback of one player."""

    player: str
    state: PlaybackState
    updated_at: datetime
    first_seen_at: datetime
    app_name: str | None = None
    reported: ReportedTitle | None = None
    position: timedelta | None = None
    duration: timedelta | None = None
    position_when_first_seen: timedelta | None = None

    def position_at(self, now: datetime) -> timedelta | None:
        """Return the position at now, capped at the duration."""
        if self.position is None:
            return None
        position = self.position
        if self.state is PlaybackState.PLAYING:
            position += now - self.updated_at
        if self.duration is not None and position > self.duration:
            return self.duration
        return position
