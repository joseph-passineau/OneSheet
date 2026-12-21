"""Build everything the display needs to draw one screen."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum

from onesheet.now_playing import Choice, ManualPick, MatchedPlayback
from onesheet.playback import Playback
from onesheet.playing_content import detected_content, manual_content
from onesheet.settings import Dimming, ProtectionSettings
from onesheet.titles import Title

NOW_PLAYING_MARQUEE = "Now playing"
INTERMISSION_MARQUEE = "Intermission"
WELCOME_MARQUEE = "Welcome"
UNKNOWN_HEADING = "What are you watching?"
UNKNOWN_MESSAGE = "Scan to show the poster"
AFTER_START_MESSAGE = "The posters will be right back"
AFTER_START_LINE = "Pick a title or change settings from your phone. Scan, or open"
UNKNOWN_LINE_TAIL = ", but we can't tell what. Scan to pick the title, or open"
UNKNOWN_APP_FALLBACK = "Something is playing"
SETUP_MARQUEE = "Welcome"
SETUP_HEADING = "Set up your display"
SETUP_LINE = "Use a phone on the same Wi-Fi network, or open"
SETUP_MESSAGE = "Scan with your phone's camera"
SETUP_PHONE_HEADING = "Almost showtime"
SETUP_PHONE_LINE = "Finish the setup on your phone."
SETUP_PHONE_MESSAGE = "The show starts when you're done"
SETUP_CODE_LINE = "Then type this number on your phone:"
SETUP_PHONE_CODE_LINE = "If your phone asks for a number, type:"
SETUP_OTHER_DEVICE_LINE = "The number to type is on the Raspberry Pi's own screen."


class DisplayState(StrEnum):
    """The states the display can draw."""

    NOW_PLAYING = "now-playing"
    INTERMISSION = "intermission"
    NOTICE = "notice"
    IDLE = "idle"
    DARK = "dark"


MARQUEE_BY_STATE = {
    DisplayState.NOW_PLAYING: NOW_PLAYING_MARQUEE,
    DisplayState.INTERMISSION: INTERMISSION_MARQUEE,
}


@dataclass(frozen=True)
class Timing:
    """How long the phases last, shortened by the simulator."""

    first_minute: timedelta = timedelta(minutes=1)
    play_minimum: timedelta = timedelta(minutes=10)
    absence_limit: timedelta = timedelta(minutes=30)
    minute: timedelta = timedelta(minutes=1)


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
class Ask:
    """The question shown instead of the idle poster's facts."""

    question: str
    detail: str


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
    ask: Ask | None = None
    shift: bool = True
    dimmed: bool = False
    poster_id: str | None = None


def title_identifier(title: Title) -> str:
    """Return the display's stable identifier for a title."""
    return f"{title.kind.value}:{title.tmdb_id}"


KNOWN_PLAYING_STATES = frozenset({DisplayState.NOW_PLAYING, DisplayState.INTERMISSION})


def apply_protection(content: DisplayContent, protection: ProtectionSettings) -> DisplayContent:
    """Set the shift and dimming of a screen from the protection settings."""
    dimmed = protection.dim is Dimming.ALWAYS or (
        protection.dim is Dimming.PLAYING and content.state in KNOWN_PLAYING_STATES
    )
    return replace(content, shift=protection.shift, dimmed=dimmed)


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
        poster_id=title_identifier(title) if poster is not None else None,
    )


def _make_playing_content(
    state: str,
    title: Title,
    facts: list[tuple[str, str]],
    progress: int | None,
    message: str | None,
) -> DisplayContent:
    return _known_content(title, DisplayState(state), facts, progress, message)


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


def setup_content(phone_present: bool) -> DisplayContent:
    """Build the notice shown until the first setup is done."""
    if phone_present:
        notice = Notice(heading=SETUP_PHONE_HEADING, lines=[SETUP_PHONE_LINE], show_code=False)
        message = SETUP_PHONE_MESSAGE
    else:
        notice = Notice(heading=SETUP_HEADING, lines=[SETUP_LINE], show_code=True)
        message = SETUP_MESSAGE
    return DisplayContent(
        state=DisplayState.NOTICE,
        marquee=SETUP_MARQUEE,
        poster=None,
        facts=[],
        progress=None,
        message=message,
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


def build_content(
    choice: Choice,
    now: datetime,
    poster_path: str | None = None,
) -> DisplayContent:
    """Build the screen content for the current choice."""

    def make_content(
        state: str,
        title: Title,
        facts: list[tuple[str, str]],
        progress: int | None,
        message: str | None,
    ) -> DisplayContent:
        chosen = title if poster_path is None else replace(title, poster_path=poster_path)
        return _make_playing_content(state, chosen, facts, progress, message)

    if isinstance(choice, ManualPick):
        return manual_content(choice, now, make_content)
    if isinstance(choice, MatchedPlayback):
        if choice.title is None:
            return _unknown_content(choice.playback)
        return detected_content(choice, now, make_content)
    return _nothing_content()
