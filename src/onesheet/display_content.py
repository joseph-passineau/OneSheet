"""Build everything the display needs to draw one screen."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum

from onesheet.display_format import (
    format_runtime,
    format_time,
    format_time_left,
    progress_percent,
)
from onesheet.now_playing import Choice, ManualPick, MatchedPlayback, estimated_end
from onesheet.playback import Playback, PlaybackState, ReportedTitle
from onesheet.titles import Title, TitleKind

NOW_PLAYING_MARQUEE = "Now playing"
INTERMISSION_MARQUEE = "Intermission"
WELCOME_MARQUEE = "Welcome"
UNKNOWN_HEADING = "What are you watching?"
UNKNOWN_MESSAGE = "Scan to show the poster"
AFTER_START_MESSAGE = "The posters will be right back"
AFTER_START_LINE = "Pick a title or change settings from your phone. Scan, or open"
CREDITS_MESSAGE = "Please remain seated for the credits"
UNKNOWN_LINE_TAIL = ", but we can't tell what. Scan to pick the title, or open"
UNKNOWN_APP_FALLBACK = "Something is playing"
STARTED_WINDOW = timedelta(minutes=2)
CLOSING_WINDOW = timedelta(minutes=5)


class DisplayState(StrEnum):
    """The states the display can draw."""

    NOW_PLAYING = "now-playing"
    INTERMISSION = "intermission"
    NOTICE = "notice"


MARQUEE_BY_STATE = {
    DisplayState.NOW_PLAYING: NOW_PLAYING_MARQUEE,
    DisplayState.INTERMISSION: INTERMISSION_MARQUEE,
}


@dataclass(frozen=True)
class Poster:
    """A poster to draw in the lightbox."""

    path: str
    title: str


@dataclass(frozen=True)
class Notice:
    """Text shown instead of a poster, plus whether to show a QR code."""

    heading: str
    lines: list[str]
    show_code: bool


@dataclass(frozen=True)
class DisplayContent:
    """One fully worded screen."""

    state: DisplayState
    marquee: str
    poster: Poster | None
    facts: list[tuple[str, str]]
    progress: int | None
    message: str | None
    notice: Notice | None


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


def _poster_and_notice(title: Title) -> tuple[Poster | None, Notice | None]:
    if title.poster_path and title.poster_path.strip():
        return Poster(path=title.poster_path, title=title.name), None
    return None, Notice(heading=title.name, lines=[], show_code=False)


def _known_content(
    title: Title,
    state: DisplayState,
    facts: list[tuple[str, str]],
    progress: int | None,
    message: str | None,
) -> DisplayContent:
    poster, notice = _poster_and_notice(title)
    return DisplayContent(
        state=state,
        marquee=MARQUEE_BY_STATE[state],
        poster=poster,
        facts=facts,
        progress=progress,
        message=message,
        notice=notice,
    )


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


def _detected_content(matched: MatchedPlayback, title: Title, now: datetime) -> DisplayContent:
    playback = matched.playback
    now_utc = now.astimezone(UTC)
    position = playback.position_at(now_utc)
    duration = playback.duration
    remaining = _remaining(position, duration)
    progress = progress_percent(position, duration)
    if playback.state is PlaybackState.PAUSED:
        end_time = now_utc + remaining if remaining is not None else None
        facts = _paused_facts(title, remaining, end_time, "Ends at", now)
        return _known_content(title, DisplayState.INTERMISSION, facts, progress, None)
    if remaining is None:
        facts = _detected_unknown_position_facts(playback, title)
    elif title.kind is TitleKind.MOVIE and remaining <= CLOSING_WINDOW:
        facts = []
        return _known_content(title, DisplayState.NOW_PLAYING, facts, progress, CREDITS_MESSAGE)
    else:
        facts = _detected_known_position_facts(playback, title, remaining, now)
    return _known_content(title, DisplayState.NOW_PLAYING, facts, progress, None)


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


def _manual_content(pick: ManualPick, now: datetime) -> DisplayContent:
    title = pick.title
    pick_utc = _pick_in_utc(pick)
    now_utc = now.astimezone(UTC)
    end = estimated_end(pick_utc, now_utc)
    remaining = max(timedelta(0), end - now_utc) if end is not None else None
    progress = _manual_progress(pick_utc, now_utc)
    if pick.paused_at is not None:
        facts = _paused_facts(title, remaining, end, "Ends around", now)
        return _known_content(title, DisplayState.INTERMISSION, facts, progress, None)
    manual_facts: list[tuple[str, str]] = [("Started", format_time(pick.picked_at, now))]
    if end is not None:
        manual_facts.append(("Ends around", format_time(end, now)))
    runtime = _runtime_fact(title)
    if runtime is not None:
        manual_facts.append(runtime)
    rated = _rating_fact(title)
    if rated is not None:
        manual_facts.append(rated)
    return _known_content(title, DisplayState.NOW_PLAYING, manual_facts, progress, None)


def _unknown_content(playback: Playback) -> DisplayContent:
    app_name = playback.app_name.strip() if playback.app_name else ""
    subject = f"{app_name} is playing" if app_name else UNKNOWN_APP_FALLBACK
    notice = Notice(heading=UNKNOWN_HEADING, lines=[subject + UNKNOWN_LINE_TAIL], show_code=True)
    return DisplayContent(
        state=DisplayState.NOTICE,
        marquee=NOW_PLAYING_MARQUEE,
        poster=None,
        facts=[],
        progress=None,
        message=UNKNOWN_MESSAGE,
        notice=notice,
    )


def _nothing_content() -> DisplayContent:
    notice = Notice(heading=UNKNOWN_HEADING, lines=[AFTER_START_LINE], show_code=True)
    return DisplayContent(
        state=DisplayState.NOTICE,
        marquee=WELCOME_MARQUEE,
        poster=None,
        facts=[],
        progress=None,
        message=AFTER_START_MESSAGE,
        notice=notice,
    )


def build_content(choice: Choice, now: datetime) -> DisplayContent:
    """Build the screen content for the current choice."""
    if isinstance(choice, ManualPick):
        return _manual_content(choice, now)
    if isinstance(choice, MatchedPlayback):
        if choice.title is None:
            return _unknown_content(choice.playback)
        return _detected_content(choice, choice.title, now)
    return _nothing_content()
