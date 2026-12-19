"""Count one play of a known title and return the moments worth saving."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum
from uuid import uuid4

from onesheet.display_content import Timing
from onesheet.now_playing import Choice, ManualPick, MatchedPlayback
from onesheet.playback import PlaybackState
from onesheet.titles import TitleKind

MAX_ADDED_PER_UPDATE = timedelta(seconds=5)


class PlaySource(StrEnum):
    """Where the play came from."""

    CAST = "cast"
    MANUAL = "manual"


@dataclass(frozen=True)
class Play:
    """One title that was Now Playing for long enough to save."""

    identifier: str
    kind: TitleKind
    tmdb_id: int
    started_at: datetime
    last_shown_at: datetime
    counted: timedelta
    source: PlaySource
    reported_title: str | None = None
    app_name: str | None = None
    player_name: str | None = None


@dataclass(frozen=True)
class _SeenTitle:
    kind: TitleKind
    tmdb_id: int
    source: PlaySource
    playing: bool
    reported_title: str | None
    app_name: str | None
    player_name: str | None


@dataclass
class _ActivePlay:
    play: Play
    playing: bool
    last_update: datetime
    saved: bool


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None


def _seen_title(choice: Choice, player_name: str | None) -> _SeenTitle | None:
    if isinstance(choice, ManualPick):
        return _SeenTitle(
            kind=choice.title.kind,
            tmdb_id=choice.title.tmdb_id,
            source=PlaySource.MANUAL,
            playing=choice.paused_at is None,
            reported_title=None,
            app_name=None,
            player_name=None,
        )
    if isinstance(choice, MatchedPlayback) and choice.title is not None:
        playback = choice.playback
        reported = playback.reported
        return _SeenTitle(
            kind=choice.title.kind,
            tmdb_id=choice.title.tmdb_id,
            source=PlaySource.CAST,
            playing=playback.state is PlaybackState.PLAYING,
            reported_title=_clean(reported.name) if reported is not None else None,
            app_name=_clean(playback.app_name),
            player_name=_clean(player_name),
        )
    return None


def _same_title(active: _ActivePlay, seen: _SeenTitle) -> bool:
    return active.play.kind is seen.kind and active.play.tmdb_id == seen.tmdb_id


def _start(seen: _SeenTitle, now: datetime) -> _ActivePlay:
    play = Play(
        identifier=uuid4().hex,
        kind=seen.kind,
        tmdb_id=seen.tmdb_id,
        started_at=now,
        last_shown_at=now,
        counted=timedelta(0),
        source=seen.source,
        reported_title=seen.reported_title,
        app_name=seen.app_name,
        player_name=seen.player_name,
    )
    return _ActivePlay(play=play, playing=seen.playing, last_update=now, saved=False)


class PlayCounter:
    """Follow the engine's choice and count each play."""

    def __init__(self, timing: Timing | None = None) -> None:
        self._timing = Timing() if timing is None else timing
        self._active: _ActivePlay | None = None

    @property
    def current_title(self) -> tuple[TitleKind, int] | None:
        """Return the title of the play in progress, if any."""
        if self._active is None:
            return None
        return (self._active.play.kind, self._active.play.tmdb_id)

    def _accumulate(self, active: _ActivePlay, now: datetime) -> None:
        if active.playing:
            elapsed = now - active.last_update
            if elapsed > timedelta(0):
                active.play = replace(
                    active.play,
                    counted=active.play.counted + min(elapsed, MAX_ADDED_PER_UPDATE),
                )
        active.last_update = now

    def _threshold_play(self, active: _ActivePlay) -> Play | None:
        if active.saved or active.play.counted < self._timing.play_minimum:
            return None
        active.saved = True
        return active.play

    def _continue_same_title(
        self, active: _ActivePlay, seen: _SeenTitle, now: datetime
    ) -> Play | None:
        active.play = replace(
            active.play,
            last_shown_at=now,
            source=seen.source,
            reported_title=seen.reported_title or active.play.reported_title,
            app_name=seen.app_name or active.play.app_name,
            player_name=seen.player_name or active.play.player_name,
        )
        active.playing = seen.playing
        return self._threshold_play(active)

    def _ended_or_absent(
        self, active: _ActivePlay, seen: _SeenTitle | None, now: datetime
    ) -> Play | None:
        ended = (
            True
            if seen is not None
            else now - active.play.last_shown_at >= self._timing.absence_limit
        )
        reached = active.play.counted >= self._timing.play_minimum
        if ended:
            self._active = _start(seen, now) if seen is not None else None
            return active.play if (active.saved or reached) else None
        active.playing = False
        if not active.saved and reached:
            active.saved = True
            return active.play
        return None

    def update(
        self,
        choice: Choice,
        now: datetime,
        player_name: str | None = None,
    ) -> Play | None:
        """Observe the current choice at now and return a Play when one is due."""
        seen = _seen_title(choice, player_name)
        active = self._active
        if active is None:
            if seen is not None:
                self._active = _start(seen, now)
            return None
        self._accumulate(active, now)
        if seen is not None and _same_title(active, seen):
            return self._continue_same_title(active, seen, now)
        return self._ended_or_absent(active, seen, now)

    def finish(self, now: datetime) -> Play | None:
        """Save the current play as ended when the service stops."""
        active = self._active
        if active is None:
            return None
        self._accumulate(active, now)
        self._active = None
        if active.play.counted >= self._timing.play_minimum:
            return active.play
        return None
