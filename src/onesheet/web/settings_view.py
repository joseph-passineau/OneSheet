"""Turn settings into the worded views for the companion."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import time

from pydantic import BaseModel

from onesheet.display_format import format_duration_words, format_time_of_day
from onesheet.history import HistoryTitle
from onesheet.settings import (
    Dimming,
    IdleKind,
    PosterLanguage,
    ProtectionSettings,
    RatingLimit,
    Rotation,
    Settings,
)
from onesheet.web.history_view import history_count_text
from onesheet.web.view_parts import SEPARATOR

PLAYING_PAGE_TITLE = "When something is playing"
IDLE_PAGE_TITLE = "When nothing is playing"
HISTORY_PAGE_TITLE = "History"
PROTECTION_PAGE_TITLE = "Burn-in protection"
ABOUT_PAGE_TITLE = "About"
ABOUT_PAGE_LINE = "Version and credits"
DARK_LINE = "Screen stays dark"
ANY_RATING_LINE = "any rating"
UP_TO_LINE = "up to {limit}"
ONE_POSTER_LINE = "One poster per title"
CHANGE_POSTERS_LINE = "Change posters every {minutes} minutes"
SHIFT_ON_LINE = "Image shift on"
SHIFT_OFF_LINE = "Image shift off"
NIGHT_DARK_LINE = "dark from {start} to {end}"
QUIET_DARK_LINE = "dark after {duration}"
NEVER_DARK_LINE = "never dark"
CLOCK_FORMAT = "{hour:02d}:{minute:02d}"

_KIND_NAMES = {
    IdleKind.PREVIOUSLY_SHOWN: "Previously shown",
    IdleKind.COMING_SOON: "Coming soon",
    IdleKind.JUST_RELEASED: "Just released",
}
_LIMIT_NAMES = {
    RatingLimit.G: "G",
    RatingLimit.PG: "PG",
    RatingLimit.PG13: "PG-13",
    RatingLimit.R: "R",
}


class SettingsPageView(BaseModel):
    page: str
    title: str
    line: str


class IdleSettingsView(BaseModel):
    kinds: list[IdleKind]
    rating_limit: RatingLimit
    time_per_poster_seconds: int


class PlayingSettingsView(BaseModel):
    other_posters: bool
    minutes_per_poster: int


class ProtectionSettingsView(BaseModel):
    shift: bool
    dim: Dimming
    dark_after_minutes: int | None
    night: bool
    night_from: str
    night_to: str


class LanguageSettingsView(BaseModel):
    posters: PosterLanguage


class PlayersSettingsView(BaseModel):
    followed: list[str] | None


class ScreenSettingsView(BaseModel):
    rotation: Rotation


class SettingsValuesView(BaseModel):
    idle: IdleSettingsView
    playing: PlayingSettingsView
    protection: ProtectionSettingsView
    language: LanguageSettingsView
    players: PlayersSettingsView
    screen: ScreenSettingsView


class SettingsView(BaseModel):
    pages: list[SettingsPageView]
    values: SettingsValuesView


def _lower_first(text: str) -> str:
    return text[:1].lower() + text[1:]


def _kinds_text(kinds: tuple[IdleKind, ...]) -> str:
    if not kinds:
        return DARK_LINE
    names = [_KIND_NAMES[kind] for kind in kinds]
    rest = ", ".join(_lower_first(name) for name in names[1:])
    return names[0] if not rest else f"{names[0]}, {rest}"


def _limit_text(limit: RatingLimit) -> str:
    if limit is RatingLimit.ANY:
        return ANY_RATING_LINE
    return UP_TO_LINE.format(limit=_LIMIT_NAMES[limit])


def _playing_line(other_posters: bool, minutes: int) -> str:
    if not other_posters:
        return ONE_POSTER_LINE
    return CHANGE_POSTERS_LINE.format(minutes=minutes)


def _protection_line(protection: ProtectionSettings) -> str:
    shift = SHIFT_ON_LINE if protection.shift else SHIFT_OFF_LINE
    if protection.night:
        dark = NIGHT_DARK_LINE.format(
            start=format_time_of_day(protection.night_from),
            end=format_time_of_day(protection.night_to),
        )
    elif protection.dark_after_minutes is None:
        dark = NEVER_DARK_LINE
    else:
        dark = QUIET_DARK_LINE.format(duration=format_duration_words(protection.dark_after_minutes))
    return f"{shift}{SEPARATOR}{dark}"


def _clock_text(value: time) -> str:
    return CLOCK_FORMAT.format(hour=value.hour, minute=value.minute)


def build_settings_view(settings: Settings, history_titles: Sequence[HistoryTitle]) -> SettingsView:
    """Build the settings menu lines and the values of each page."""
    idle = settings.idle
    playing = settings.playing
    protection = settings.protection
    idle_line = f"{_kinds_text(idle.kinds)} \u00b7 {_limit_text(idle.rating_limit)}"
    if not idle.kinds:
        idle_line = DARK_LINE
    pages = [
        SettingsPageView(
            page="playing",
            title=PLAYING_PAGE_TITLE,
            line=_playing_line(playing.other_posters, playing.minutes_per_poster),
        ),
        SettingsPageView(page="idle", title=IDLE_PAGE_TITLE, line=idle_line),
        SettingsPageView(
            page="history",
            title=HISTORY_PAGE_TITLE,
            line=history_count_text(len(history_titles)),
        ),
        SettingsPageView(
            page="protection",
            title=PROTECTION_PAGE_TITLE,
            line=_protection_line(protection),
        ),
        SettingsPageView(page="about", title=ABOUT_PAGE_TITLE, line=ABOUT_PAGE_LINE),
    ]
    values = SettingsValuesView(
        idle=IdleSettingsView(
            kinds=list(idle.kinds),
            rating_limit=idle.rating_limit,
            time_per_poster_seconds=idle.time_per_poster_seconds,
        ),
        playing=PlayingSettingsView(
            other_posters=playing.other_posters,
            minutes_per_poster=playing.minutes_per_poster,
        ),
        protection=ProtectionSettingsView(
            shift=protection.shift,
            dim=protection.dim,
            dark_after_minutes=protection.dark_after_minutes,
            night=protection.night,
            night_from=_clock_text(protection.night_from),
            night_to=_clock_text(protection.night_to),
        ),
        language=LanguageSettingsView(posters=settings.language.posters),
        players=PlayersSettingsView(
            followed=(
                list(settings.players.followed) if settings.players.followed is not None else None
            )
        ),
        screen=ScreenSettingsView(rotation=settings.screen.rotation),
    )
    return SettingsView(pages=pages, values=values)
