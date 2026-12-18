"""Turn engine states and catalog results into worded views for the pages."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from enum import StrEnum

from pydantic import BaseModel, Field

from onesheet.display_content import UNKNOWN_APP_FALLBACK, UNKNOWN_HEADING, DisplayState
from onesheet.display_content import Notice as ContentNotice
from onesheet.display_format import format_runtime
from onesheet.engine import EngineState
from onesheet.now_playing import ManualPick, MatchedPlayback
from onesheet.titles import Candidate, Title, TitleKind

PosterUrl = Callable[[str, str], str]

DISPLAY_POSTER_SIZE = "original"
COMPANION_POSTER_SIZE = "w185"
NO_NETWORK_MARQUEE = "Stand by"
NO_NETWORK_HEADING = "No network connection"
NO_NETWORK_LINES = (
    "Check that your Wi-Fi is working.",
    "If its name or password is wrong, connect this Raspberry Pi to your router with a cable.",
)
NO_NETWORK_MESSAGE = "Trying again every few seconds"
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
MOVIE_LABEL = "Movie"
TV_LABEL = "TV show"
DEFAULT_PLAYER = "A player"
SEPARATOR = " \u00b7 "


class DisplayPoster(BaseModel):
    url: str
    title: str


class NoticeLine(BaseModel):
    text: str
    address: str | None = None


class DisplayNotice(BaseModel):
    heading: str
    lines: list[NoticeLine]


class DisplayView(BaseModel):
    state: DisplayState
    marquee: str
    poster: DisplayPoster | None
    facts: list[tuple[str, str]]
    progress: int | None
    message: str | None
    notice: DisplayNotice | None
    companion_address: str | None
    show_code: bool


class CompanionKind(StrEnum):
    DETECTED = "detected"
    MANUAL = "manual"
    PAUSED = "paused"
    UNKNOWN = "unknown"
    NEAR = "near"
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


def _notice_from_content(notice: ContentNotice, companion_address: str | None) -> DisplayNotice:
    lines: list[NoticeLine] = []
    for index, line in enumerate(notice.lines):
        address = (
            companion_address
            if notice.show_code and companion_address is not None and index == len(notice.lines) - 1
            else None
        )
        lines.append(NoticeLine(text=line, address=address))
    return DisplayNotice(heading=notice.heading, lines=lines)


def _no_network_view() -> DisplayView:
    return DisplayView(
        state=DisplayState.NOTICE,
        marquee=NO_NETWORK_MARQUEE,
        poster=None,
        facts=[],
        progress=None,
        message=NO_NETWORK_MESSAGE,
        notice=DisplayNotice(
            heading=NO_NETWORK_HEADING,
            lines=[NoticeLine(text=line) for line in NO_NETWORK_LINES],
        ),
        companion_address=None,
        show_code=False,
    )


def build_display_view(
    state: EngineState,
    poster_url: PosterUrl,
    companion_address: str | None,
) -> DisplayView:
    """Build the display view, replacing a code notice when there is no address."""
    content = state.content
    if content.notice is not None and content.notice.show_code and companion_address is None:
        return _no_network_view()
    poster = None
    if content.poster is not None:
        poster = DisplayPoster(
            url=poster_url(content.poster.path, DISPLAY_POSTER_SIZE),
            title=content.poster.title,
        )
    notice = None
    show_code = False
    if content.notice is not None:
        show_code = content.notice.show_code
        notice = _notice_from_content(content.notice, companion_address)
    return DisplayView(
        state=content.state,
        marquee=content.marquee,
        poster=poster,
        facts=content.facts,
        progress=content.progress,
        message=content.message,
        notice=notice,
        companion_address=companion_address,
        show_code=show_code,
    )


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
    if path is None or not path.strip():
        return None
    return poster_url(path.strip(), COMPANION_POSTER_SIZE)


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


def build_companion_view(state: EngineState, poster_url: PosterUrl) -> CompanionView:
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
    return CompanionView(kind=CompanionKind.NOTHING, lines=[NOTHING_PLAYING])
