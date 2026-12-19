"""Build display content for a title that is playing."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from onesheet.display_format import (
    format_runtime,
    format_time,
    format_time_left,
    progress_percent,
)
from onesheet.now_playing import ManualPick, MatchedPlayback, estimated_end
from onesheet.playback import Playback, PlaybackState, ReportedTitle
from onesheet.titles import Title, TitleKind

if TYPE_CHECKING:
    from onesheet.display_content import DisplayContent

CREDITS_MESSAGE = "Please remain seated for the credits"
NOW_PLAYING_STATE = "now-playing"
INTERMISSION_STATE = "intermission"
STARTED_WINDOW = timedelta(minutes=2)
CLOSING_WINDOW = timedelta(minutes=5)

ContentMaker = Callable[
    [str, Title, list[tuple[str, str]], int | None, str | None],
    "DisplayContent",
]


def _remaining(position: timedelta | None, duration: timedelta | None) -> timedelta | None:
    if position is None or duration is None:
        return None
    return max(timedelta(0), duration - position)


def _rating_fact(title: Title) -> tuple[str, str] | None:
    if title.certification and title.certification.strip():
        return "Rated", title.certification.strip()
    return None


def _runtime_fact(title: Title) -> tuple[str, str] | None:
    if title.runtime is None:
        return None
    return "Runtime", format_runtime(title.runtime)


def _season_fact(reported: ReportedTitle | None) -> tuple[str, str] | None:
    if reported is None:
        return None
    season, episode = reported.season, reported.episode
    if season is not None and episode is not None:
        return f"Season {season}", f"Episode {episode}"
    if season is not None:
        return "Season", str(season)
    if episode is not None:
        return "Episode", str(episode)
    return None


def _paused_facts(
    title: Title,
    remaining: timedelta | None,
    end_time: datetime | None,
    end_label: str,
    now: datetime,
) -> list[tuple[str, str]]:
    facts: list[tuple[str, str]] = []
    if remaining is not None and end_time is not None:
        facts.append((end_label, format_time(end_time, now)))
        facts.append(("Time left", format_time_left(remaining)))
    rated = _rating_fact(title)
    if rated is not None:
        facts.append(rated)
    return facts


def _detected_unknown_position_facts(playback: Playback, title: Title) -> list[tuple[str, str]]:
    facts: list[tuple[str, str]] = []
    if title.kind is TitleKind.TV:
        season = _season_fact(playback.reported)
        if season is not None:
            facts.append(season)
    runtime = _runtime_fact(title)
    if runtime is not None:
        facts.append(runtime)
    rated = _rating_fact(title)
    if rated is not None:
        facts.append(rated)
    return facts


def _started_fact(playback: Playback, now: datetime) -> tuple[str, str] | None:
    position = playback.position_when_first_seen
    if position is None or position >= STARTED_WINDOW:
        return None
    started = playback.first_seen_at.astimezone(UTC) - position
    return "Started", format_time(started, now)


def _detected_known_position_facts(
    playback: Playback,
    title: Title,
    remaining: timedelta,
    now: datetime,
) -> list[tuple[str, str]]:
    facts: list[tuple[str, str]] = []
    if title.kind is TitleKind.TV:
        season = _season_fact(playback.reported)
        if season is not None:
            facts.append(season)
    else:
        started = _started_fact(playback, now)
        if started is not None:
            facts.append(started)
    facts.append(("Ends at", format_time(now.astimezone(UTC) + remaining, now)))
    facts.append(("Time left", format_time_left(remaining)))
    rated = _rating_fact(title)
    if rated is not None:
        facts.append(rated)
    return facts


def _detected_content(
    matched: MatchedPlayback,
    title: Title,
    now: datetime,
    make_content: ContentMaker,
) -> DisplayContent:
    playback = matched.playback
    now_utc = now.astimezone(UTC)
    position = playback.position_at(now_utc)
    duration = playback.duration
    remaining = _remaining(position, duration)
    progress = progress_percent(position, duration)
    if playback.state is PlaybackState.PAUSED:
        end_time = now_utc + remaining if remaining is not None else None
        facts = _paused_facts(title, remaining, end_time, "Ends at", now)
        return make_content(INTERMISSION_STATE, title, facts, progress, None)
    if remaining is None:
        facts = _detected_unknown_position_facts(playback, title)
    elif title.kind is TitleKind.MOVIE and remaining <= CLOSING_WINDOW:
        return make_content(NOW_PLAYING_STATE, title, [], progress, CREDITS_MESSAGE)
    else:
        facts = _detected_known_position_facts(playback, title, remaining, now)
    return make_content(NOW_PLAYING_STATE, title, facts, progress, None)


def _manual_progress(pick: ManualPick, now: datetime) -> int | None:
    runtime = pick.title.runtime
    if runtime is None or runtime <= timedelta(0):
        return None
    effective_now = pick.paused_at if pick.paused_at is not None else now
    elapsed = effective_now - pick.picked_at - pick.total_paused
    elapsed = max(timedelta(0), min(runtime, elapsed))
    return progress_percent(elapsed, runtime)


def _pick_in_utc(pick: ManualPick) -> ManualPick:
    paused_at = pick.paused_at.astimezone(UTC) if pick.paused_at is not None else None
    return replace(
        pick,
        picked_at=pick.picked_at.astimezone(UTC),
        paused_at=paused_at,
    )


def manual_content(pick: ManualPick, now: datetime, make_content: ContentMaker) -> DisplayContent:
    """Build the screen content for a title picked by hand."""
    title = pick.title
    pick_utc = _pick_in_utc(pick)
    now_utc = now.astimezone(UTC)
    end = estimated_end(pick_utc, now_utc)
    remaining = max(timedelta(0), end - now_utc) if end is not None else None
    progress = _manual_progress(pick_utc, now_utc)
    if pick.paused_at is not None:
        facts = _paused_facts(title, remaining, end, "Ends around", now)
        return make_content(INTERMISSION_STATE, title, facts, progress, None)
    manual_facts: list[tuple[str, str]] = [("Started", format_time(pick.picked_at, now))]
    if end is not None:
        manual_facts.append(("Ends around", format_time(end, now)))
    runtime = _runtime_fact(title)
    if runtime is not None:
        manual_facts.append(runtime)
    rated = _rating_fact(title)
    if rated is not None:
        manual_facts.append(rated)
    return make_content(NOW_PLAYING_STATE, title, manual_facts, progress, None)


def detected_content(
    matched: MatchedPlayback, now: datetime, make_content: ContentMaker
) -> DisplayContent:
    """Build the screen content for a matched title reported by a player."""
    assert matched.title is not None
    return _detected_content(matched, matched.title, now, make_content)
