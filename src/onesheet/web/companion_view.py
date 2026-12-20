"""Turn engine states and catalog results into worded companion views."""

from __future__ import annotations

from collections.abc import Sequence
from enum import StrEnum

from pydantic import BaseModel, Field

from onesheet.darkness import DarkReason
from onesheet.display_content import UNKNOWN_APP_FALLBACK, UNKNOWN_HEADING, DisplayState
from onesheet.display_format import (
    format_duration_words,
    format_runtime,
    format_time_of_day,
)
from onesheet.engine import EngineState
from onesheet.now_playing import ManualPick, MatchedPlayback
from onesheet.settings import Settings
from onesheet.titles import Candidate, Title, TitleKind
from onesheet.web.view_parts import (
    DEFAULT_PLAYER,
    MOVIE_LABEL,
    SEPARATOR,
    TV_LABEL,
    PosterUrl,
    poster_link,
)

COMPANION_POSTER_SIZE = "w185"
UNKNOWN_HEADING_COMPANION = UNKNOWN_HEADING
NEAR_HEADING = "Is it one of these?"
NEAR_SENTENCE = "{player} says \u201c{reported}\u201d. No title has exactly that name."
UNKNOWN_SENTENCE = "{subject} on {player}, but it doesn't say what."
PLAYING_ON = "Playing on {player}"
PAUSED_ON = "Paused on {player}"
PICKED_BY_HAND = "Picked by hand"
INTERMISSION_LINE = "Intermission"
ENDS_AT = "Ends at {value}"
ENDS_AROUND = "Ends around {value}"
TIME_LEFT = "{value} left"
PICK_HINT = "This changes the display only. It doesn't control your TV."
NOTHING_PLAYING = "Nothing is playing"
NIGHT_DARK_SENTENCE = "The screen is dark until {end}."
QUIET_DARK_SENTENCE = "The screen went dark after {duration} without a title."


class CompanionKind(StrEnum):
    DETECTED = "detected"
    MANUAL = "manual"
    PAUSED = "paused"
    UNKNOWN = "unknown"
    NEAR = "near"
    IDLE = "idle"
    NOTHING = "nothing"


class CompanionOption(BaseModel):
    kind: TitleKind
    tmdb_id: int
    name: str
    meta: str
    poster_url: str | None


class CompanionView(BaseModel):
    kind: CompanionKind
    title: str | None = None
    meta: str | None = None
    poster_url: str | None = None
    heading: str | None = None
    lines: list[str] = Field(default_factory=list)
    suggestions: list[CompanionOption] = Field(default_factory=list)
    hint: str | None = None
    can_light_up: bool = False
    version: str = ""


def _title_meta(title: Title) -> str | None:
    parts: list[str] = []
    if title.year is not None:
        parts.append(str(title.year))
    if title.runtime is not None:
        parts.append(format_runtime(title.runtime))
    if title.certification is not None and title.certification.strip():
        parts.append(title.certification.strip())
    if not parts:
        return None
    return SEPARATOR.join(parts)


def _poster_link(poster_url: PosterUrl, path: str | None) -> str | None:
    return poster_link(poster_url, path, COMPANION_POSTER_SIZE)


def _fact(content_lines: list[tuple[str, str]], label: str) -> str | None:
    for name, value in content_lines:
        if name == label:
            return value
    return None


def _option(candidate: Candidate, poster_url: PosterUrl) -> CompanionOption:
    label = MOVIE_LABEL if candidate.kind is TitleKind.MOVIE else TV_LABEL
    meta = f"{label}{SEPARATOR}{candidate.year}" if candidate.year is not None else label
    return CompanionOption(
        kind=candidate.kind,
        tmdb_id=candidate.tmdb_id,
        name=candidate.name,
        meta=meta,
        poster_url=_poster_link(poster_url, candidate.poster_path),
    )


def option_list(candidates: Sequence[Candidate], poster_url: PosterUrl) -> list[CompanionOption]:
    return [_option(candidate, poster_url) for candidate in candidates]


def _title_fields(title: Title, poster_url: PosterUrl) -> tuple[str, str | None, str | None]:
    return title.name, _title_meta(title), _poster_link(poster_url, title.poster_path)


def _detected_view(
    state: EngineState,
    matched: MatchedPlayback,
    poster_url: PosterUrl,
) -> CompanionView:
    assert matched.title is not None
    content = state.content
    player = state.player_name or DEFAULT_PLAYER
    lines: list[str] = []
    if content.state is DisplayState.INTERMISSION:
        lines.append(PAUSED_ON.format(player=player))
        left = _fact(content.facts, "Time left")
        if left is not None:
            lines.append(TIME_LEFT.format(value=left))
    else:
        lines.append(PLAYING_ON.format(player=player))
        ends = _fact(content.facts, "Ends at")
        if ends is not None:
            lines.append(ENDS_AT.format(value=ends))
    name, meta, poster = _title_fields(matched.title, poster_url)
    return CompanionView(
        kind=CompanionKind.DETECTED,
        title=name,
        meta=meta,
        poster_url=poster,
        lines=lines,
    )


def _pick_view(
    pick: ManualPick, facts: list[tuple[str, str]], poster_url: PosterUrl
) -> CompanionView:
    paused = pick.paused_at is not None
    lines: list[str] = [INTERMISSION_LINE if paused else PICKED_BY_HAND]
    if paused:
        left = _fact(facts, "Time left")
        if left is not None:
            lines.append(TIME_LEFT.format(value=left))
    else:
        ends = _fact(facts, "Ends around")
        if ends is not None:
            lines.append(ENDS_AROUND.format(value=ends))
    name, meta, poster = _title_fields(pick.title, poster_url)
    kind = CompanionKind.PAUSED if paused else CompanionKind.MANUAL
    return CompanionView(
        kind=kind,
        title=name,
        meta=meta,
        poster_url=poster,
        lines=lines,
        hint=PICK_HINT,
    )


def _unknown_view(matched: MatchedPlayback, state: EngineState) -> CompanionView:
    app_name = matched.playback.app_name.strip() if matched.playback.app_name else ""
    subject = f"{app_name} is playing" if app_name else UNKNOWN_APP_FALLBACK
    player = state.player_name or DEFAULT_PLAYER
    return CompanionView(
        kind=CompanionKind.UNKNOWN,
        heading=UNKNOWN_HEADING_COMPANION,
        lines=[UNKNOWN_SENTENCE.format(subject=subject, player=player)],
    )


def _near_view(
    matched: MatchedPlayback, state: EngineState, poster_url: PosterUrl
) -> CompanionView:
    player = state.player_name or DEFAULT_PLAYER
    reported = state.reported_name or ""
    return CompanionView(
        kind=CompanionKind.NEAR,
        heading=NEAR_HEADING,
        lines=[NEAR_SENTENCE.format(player=player, reported=reported)],
        suggestions=option_list(matched.suggestions, poster_url),
    )


def _dark_lines(state: EngineState, settings: Settings | None) -> list[str]:
    lines = [NOTHING_PLAYING]
    if state.dark_reason is DarkReason.NIGHT and settings is not None:
        lines.append(
            NIGHT_DARK_SENTENCE.format(end=format_time_of_day(settings.protection.night_to))
        )
    elif (
        state.dark_reason is DarkReason.QUIET
        and settings is not None
        and settings.protection.dark_after_minutes is not None
    ):
        lines.append(
            QUIET_DARK_SENTENCE.format(
                duration=format_duration_words(settings.protection.dark_after_minutes)
            )
        )
    return lines


def _idle_view(
    state: EngineState, poster_url: PosterUrl, settings: Settings | None
) -> CompanionView:
    content = state.content
    if content.state is DisplayState.DARK:
        return CompanionView(
            kind=CompanionKind.NOTHING,
            lines=_dark_lines(state, settings),
            can_light_up=state.dark_reason is not None,
        )
    if content.state is DisplayState.IDLE and content.poster is not None:
        return CompanionView(
            kind=CompanionKind.IDLE,
            title=content.poster.title,
            meta=content.marquee,
            poster_url=_poster_link(poster_url, content.poster.path),
            lines=[NOTHING_PLAYING],
        )
    return CompanionView(kind=CompanionKind.NOTHING, lines=[NOTHING_PLAYING])


def build_companion_view(
    state: EngineState,
    poster_url: PosterUrl,
    settings: Settings | None = None,
) -> CompanionView:
    """Build the companion view for the current state."""
    choice = state.choice
    if isinstance(choice, ManualPick):
        return _pick_view(choice, state.content.facts, poster_url)
    if isinstance(choice, MatchedPlayback):
        if choice.title is not None:
            return _detected_view(state, choice, poster_url)
        if choice.suggestions:
            return _near_view(choice, state, poster_url)
        return _unknown_view(choice, state)
    return _idle_view(state, poster_url, settings)
