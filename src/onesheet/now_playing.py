"""Decide what is Now Playing from matched players and the manual pick."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import TypeAlias

from onesheet.playback import Playback, PlaybackState
from onesheet.titles import Candidate, Title

MAX_PICK_HOURS = 6
MAX_PICK_TIME = timedelta(hours=MAX_PICK_HOURS)


@dataclass(frozen=True)
class MatchedPlayback:
    """One player's playback and its accepted match or suggestions."""

    playback: Playback
    title: Title | None = None
    suggestions: list[Candidate] = field(default_factory=list)


@dataclass(frozen=True)
class ManualPick:
    """A title picked by hand, with the players at that moment."""

    title: Title
    picked_at: datetime
    paused_at: datetime | None = None
    total_paused: timedelta = timedelta(0)
    player_snapshot: dict[str, Title | None] = field(default_factory=dict)


Choice: TypeAlias = ManualPick | MatchedPlayback | None


def pause(pick: ManualPick, now: datetime) -> ManualPick:
    """Pause a manual pick at now."""
    if pick.paused_at is not None:
        return replace(pick)
    return replace(pick, paused_at=now)


def resume(pick: ManualPick, now: datetime) -> ManualPick:
    """Resume a paused manual pick at now."""
    if pick.paused_at is None:
        return replace(pick)
    elapsed = now - pick.paused_at
    return replace(pick, paused_at=None, total_paused=pick.total_paused + elapsed)


def estimated_end(pick: ManualPick, now: datetime) -> datetime | None:
    """Estimate when a manual pick ends, including any pause so far."""
    if pick.title.runtime is None:
        return None
    paused = pick.total_paused
    if pick.paused_at is not None:
        paused += now - pick.paused_at
    return pick.picked_at + pick.title.runtime + paused


def _time_is_over(pick: ManualPick, now: datetime) -> bool:
    if pick.paused_at is None:
        end = estimated_end(pick, now)
        if end is not None and now >= end:
            return True
    if pick.title.runtime is None and now - pick.picked_at >= MAX_PICK_TIME:
        return True
    return pick.paused_at is not None and now - pick.paused_at >= MAX_PICK_TIME


def _same_title(left: Title | None, right: Title) -> bool:
    return left is not None and left.kind is right.kind and left.tmdb_id == right.tmdb_id


def _matched_title_changed(playbacks: Sequence[MatchedPlayback], pick: ManualPick) -> bool:
    for matched in playbacks:
        if matched.title is None:
            continue
        before = pick.player_snapshot.get(matched.playback.player)
        if not _same_title(before, matched.title):
            return True
    return False


def _unknown_player_stopped(playbacks: Sequence[MatchedPlayback], pick: ManualPick) -> bool:
    active = {matched.playback.player for matched in playbacks}
    return any(
        title is None and player not in active for player, title in pick.player_snapshot.items()
    )


def _pick_is_over(pick: ManualPick, playbacks: Sequence[MatchedPlayback], now: datetime) -> bool:
    return (
        _time_is_over(pick, now)
        or _matched_title_changed(playbacks, pick)
        or _unknown_player_stopped(playbacks, pick)
    )


def _rank(playback: Playback) -> tuple[bool, datetime]:
    return playback.state is PlaybackState.PLAYING, playback.first_seen_at


def _best(candidates: Sequence[MatchedPlayback]) -> MatchedPlayback:
    return max(candidates, key=lambda matched: _rank(matched.playback))


def choose(
    playbacks: Sequence[MatchedPlayback],
    pick: ManualPick | None,
    now: datetime,
) -> Choice:
    """Return what the display should show now."""
    if pick is not None and not _pick_is_over(pick, playbacks, now):
        return pick
    matched = [entry for entry in playbacks if entry.title is not None]
    if matched:
        return _best(matched)
    unknown = [entry for entry in playbacks if entry.title is None]
    if unknown:
        return _best(unknown)
    return None
