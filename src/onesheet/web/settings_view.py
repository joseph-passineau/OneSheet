"""Turn settings and history into the worded views for the companion."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, time

from pydantic import BaseModel

from onesheet.dates import local_date
from onesheet.display_format import format_duration_words, format_time_of_day
from onesheet.history import HistoryTitle
from onesheet.idle_content import format_date
from onesheet.rating import is_allowed, rating_level
from onesheet.settings import Dimming, IdleKind, ProtectionSettings, RatingLimit, Settings
from onesheet.title_cache import TitleCache
from onesheet.titles import Title, TitleKind
from onesheet.web.view_parts import (
    MOVIE_LABEL,
    SEPARATOR,
    TV_LABEL,
    PosterUrl,
    poster_link,
)

HISTORY_POSTER_SIZE = "w185"
PLAYING_PAGE_TITLE = "When something is playing"
IDLE_PAGE_TITLE = "When nothing is playing"
HISTORY_PAGE_TITLE = "History"
PROTECTION_PAGE_TITLE = "Burn-in protection"
ABOUT_PAGE_TITLE = "About"
ABOUT_PAGE_LINE = "Version and credits"
NOTHING_YET = "Nothing yet"
DARK_LINE = "Screen stays dark"
ANY_RATING_LINE = "any rating"
UP_TO_LINE = "up to {limit}"
ABOVE_LIMIT_NOTE = "Above your rating limit, not shown"
NO_RATING_NOTE = "No rating, not shown"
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


class SettingsValuesView(BaseModel):
    idle: IdleSettingsView
    playing: PlayingSettingsView
    protection: ProtectionSettingsView


class SettingsView(BaseModel):
    pages: list[SettingsPageView]
    values: SettingsValuesView


@dataclass(frozen=True)
class HistoryViewSource:
    settings: Settings
    cache: TitleCache
    now: datetime
    poster_url: PosterUrl
    language: str


class HistoryLineView(BaseModel):
    kind: TitleKind
    tmdb_id: int
    name: str
    meta: str
    played: str
    poster_url: str | None
    note: str | None = None


class HistoryView(BaseModel):
    lines: list[HistoryLineView]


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


def _history_count_text(count: int) -> str:
    if count == 0:
        return NOTHING_YET
    if count == 1:
        return "1 title"
    return f"{count} titles"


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
            line=_history_count_text(len(history_titles)),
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
    )
    return SettingsView(pages=pages, values=values)


def _played_text(item: HistoryTitle, now: datetime) -> str:
    date_text = format_date(local_date(item.last_played, now), now.date())
    if item.play_count == 1:
        return f"Played {date_text}"
    return f"Played {item.play_count} times, last {date_text}"


def _limit_note(certification: str | None, limit: RatingLimit) -> str | None:
    if limit is RatingLimit.ANY:
        return None
    if rating_level(certification) is None:
        return NO_RATING_NOTE
    if not is_allowed(certification, limit):
        return ABOVE_LIMIT_NOTE
    return None


def _history_line(
    item: HistoryTitle,
    detail: Title | None,
    limit: RatingLimit,
    now: datetime,
    poster_url: PosterUrl,
) -> HistoryLineView:
    kind_label = MOVIE_LABEL if item.kind is TitleKind.MOVIE else TV_LABEL
    certification = detail.certification.strip() if detail and detail.certification else ""
    meta = f"{kind_label}{SEPARATOR}{certification}" if certification else kind_label
    return HistoryLineView(
        kind=item.kind,
        tmdb_id=item.tmdb_id,
        name=detail.name if detail is not None else (item.reported_name or ""),
        meta=meta,
        played=_played_text(item, now),
        poster_url=poster_link(
            poster_url,
            detail.poster_path if detail is not None else None,
            HISTORY_POSTER_SIZE,
        ),
        note=_limit_note(detail.certification if detail else None, limit),
    )


def build_history_view(
    history_titles: Sequence[HistoryTitle], source: HistoryViewSource
) -> HistoryView:
    """Build the worded lines of the history page."""
    lines = [
        _history_line(
            item,
            source.cache.get_title(item.kind, item.tmdb_id, source.language, source.now),
            source.settings.idle.rating_limit,
            source.now,
            source.poster_url,
        )
        for item in history_titles
    ]
    return HistoryView(lines=lines)
