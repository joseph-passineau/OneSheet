"""Build the display content for idle posters, unknown titles and dark."""

from __future__ import annotations

from datetime import date

from onesheet.display_content import (
    UNKNOWN_APP_FALLBACK,
    UNKNOWN_HEADING,
    Ask,
    DisplayContent,
    DisplayState,
    Poster,
    title_identifier,
)
from onesheet.display_format import format_runtime
from onesheet.idle import IdlePoster
from onesheet.playback import Playback
from onesheet.settings import IdleKind

PREVIOUSLY_SHOWN_MARQUEE = "Previously shown"
COMING_SOON_MARQUEE = "Coming soon"
JUST_RELEASED_MARQUEE = "Just released"
ADDRESS_PLACEHOLDER = "{address}"
YEAR_LIMIT_DAYS = 300
MONTHS = (
    "",
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)

MARQUEE_BY_KIND = {
    IdleKind.PREVIOUSLY_SHOWN: PREVIOUSLY_SHOWN_MARQUEE,
    IdleKind.COMING_SOON: COMING_SOON_MARQUEE,
    IdleKind.JUST_RELEASED: JUST_RELEASED_MARQUEE,
}


def format_date(value: date, today: date) -> str:
    """Format a date as October 12, adding the year when it is over 300 days away."""
    short = f"{MONTHS[value.month]} {value.day}"
    if abs((value - today).days) > YEAR_LIMIT_DAYS:
        return f"{short}, {value.year}"
    return short


def idle_facts(poster: IdlePoster, today: date) -> list[tuple[str, str]]:
    """Build the footer facts of an idle poster."""
    if poster.kind is IdleKind.COMING_SOON:
        facts: list[tuple[str, str]] = [("In theaters", format_date(poster.date, today))]
    elif poster.kind is IdleKind.JUST_RELEASED:
        facts = [("Released", format_date(poster.date, today))]
    else:
        facts = [("Last played", format_date(poster.date, today))]
    title = poster.title
    if poster.kind is not IdleKind.COMING_SOON and title.runtime is not None:
        facts.append(("Runtime", format_runtime(title.runtime)))
    if title.certification and title.certification.strip():
        facts.append(("Rated", title.certification.strip()))
    return facts


def ask_for(playback: Playback) -> Ask:
    """Word the question under an idle poster for an unknown title."""
    app_name = playback.app_name.strip() if playback.app_name else ""
    subject = f"{app_name} is playing" if app_name else UNKNOWN_APP_FALLBACK
    detail = f"{subject}. Scan to show its poster, or open {ADDRESS_PLACEHOLDER}"
    return Ask(question=UNKNOWN_HEADING, detail=detail)


def idle_content(poster: IdlePoster, today: date, ask: Ask | None = None) -> DisplayContent:
    """Build the idle screen with one poster, optionally asking about an unknown title."""
    image = (
        Poster(path=poster.title.poster_path.strip(), title=poster.title.name)
        if poster.title.poster_path and poster.title.poster_path.strip()
        else None
    )
    return DisplayContent(
        state=DisplayState.IDLE,
        marquee=MARQUEE_BY_KIND[poster.kind],
        poster=image,
        facts=idle_facts(poster, today),
        progress=None,
        message=None,
        notice=None,
        ask=ask,
        poster_id=title_identifier(poster.title) if image is not None else None,
    )


def unknown_idle_content(playback: Playback, poster: IdlePoster, today: date) -> DisplayContent:
    """Build the idle poster for an unknown playing title with the question."""
    return idle_content(poster, today, ask=ask_for(playback))


def dark_content() -> DisplayContent:
    """Build an empty dark screen."""
    return DisplayContent(
        state=DisplayState.DARK,
        marquee="",
        poster=None,
        facts=[],
        progress=None,
        message=None,
        notice=None,
        ask=None,
    )
