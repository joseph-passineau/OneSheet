"""Tests for idle poster content, unknown-title questions and dark screens."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from random import Random

import pytest
from display_helpers import NOW, make_playback
from idle_helpers import START, TODAY, make_poster, make_title, release

from onesheet.display_content import DisplayState, Timing
from onesheet.engine import Engine, EngineState
from onesheet.idle_content import (
    ADDRESS_PLACEHOLDER,
    ask_for,
    dark_content,
    format_date,
    idle_content,
    idle_facts,
    unknown_idle_content,
)
from onesheet.settings import IdleKind, IdleSettings, Settings
from onesheet.web.display_view import build_display_view

PREVIOUSLY_SHOWN = IdleKind.PREVIOUSLY_SHOWN
COMING_SOON = IdleKind.COMING_SOON
JUST_RELEASED = IdleKind.JUST_RELEASED
ADDRESS = "192.0.2.10:8080"


def _poster_url(path: str, size: str) -> str:
    return f"https://images.test/{size}{path}"


def _idle_settings(
    kinds: tuple[IdleKind, ...] = (PREVIOUSLY_SHOWN, COMING_SOON),
    limit: str = "PG",
) -> IdleSettings:
    return IdleSettings.model_validate({"kinds": kinds, "rating_limit": limit})


def test_format_date_shows_the_year_only_when_more_than_300_days_away() -> None:
    today = date(2026, 12, 20)
    assert format_date(date(2026, 10, 12), today) == "October 12"
    assert format_date(date(2024, 10, 12), today) == "October 12, 2024"
    assert format_date(date(2027, 10, 17), today) == "October 17, 2027"
    assert format_date(date(2027, 10, 16), today) == "October 16"


def test_idle_facts_for_previously_shown_just_released_and_coming_soon() -> None:
    today = date(2026, 12, 20)
    previously = make_poster(
        make_title(10, certification="G"),
        PREVIOUSLY_SHOWN,
        date(2026, 10, 12),
    )
    coming = make_poster(
        make_title(11, certification="G"),
        COMING_SOON,
        date(2027, 1, 22),
    )
    released = make_poster(
        make_title(12, certification="PG"),
        JUST_RELEASED,
        date(2026, 12, 11),
    )

    assert idle_facts(previously, today) == [
        ("Last played", "October 12"),
        ("Runtime", "2 h 12"),
        ("Rated", "G"),
    ]
    assert idle_facts(coming, today) == [
        ("In theaters", "January 22"),
        ("Rated", "G"),
    ]
    assert idle_facts(released, today) == [
        ("Released", "December 11"),
        ("Runtime", "2 h 12"),
        ("Rated", "PG"),
    ]


@pytest.mark.parametrize(
    ("kind", "marquee"),
    [
        (PREVIOUSLY_SHOWN, "Previously shown"),
        (COMING_SOON, "Coming soon"),
        (JUST_RELEASED, "Just released"),
    ],
)
def test_idle_content_uses_the_kind_marquee(kind: IdleKind, marquee: str) -> None:
    poster = make_poster(make_title(release=release(10)), kind, release(10))
    content = idle_content(poster, TODAY)

    assert content.state is DisplayState.IDLE
    assert content.marquee == marquee
    assert content.poster is not None
    assert content.poster.path == "/lighthouse.svg"
    assert content.poster.title == "The Last Lighthouse"
    assert content.facts == idle_facts(poster, TODAY)
    assert content.progress is None
    assert content.message is None
    assert content.notice is None
    assert content.ask is None


def test_ask_for_unknown_title_has_the_mockup_wording_and_fallback() -> None:
    netflix = replace(make_playback(), app_name="Netflix")
    ask = ask_for(netflix)
    assert ask.question == "What are you watching?"
    assert ask.detail.replace(ADDRESS_PLACEHOLDER, ADDRESS) == (
        "Netflix is playing. Scan to show its poster, or open 192.0.2.10:8080"
    )

    unnamed = replace(make_playback(), app_name="   ")
    fallback = ask_for(unnamed)
    assert fallback.detail.replace(ADDRESS_PLACEHOLDER, ADDRESS) == (
        "Something is playing. Scan to show its poster, or open 192.0.2.10:8080"
    )


def test_unknown_idle_content_has_poster_facts_and_the_question() -> None:
    playback = replace(make_playback(), app_name="Netflix")
    poster = make_poster(make_title(release=release(10)), COMING_SOON, release(10))
    content = unknown_idle_content(playback, poster, TODAY)

    assert content.state is DisplayState.IDLE
    assert content.marquee == "Coming soon"
    assert content.poster is not None
    assert content.ask == ask_for(playback)
    assert content.facts == idle_facts(poster, TODAY)


def test_without_an_address_the_idle_poster_keeps_its_facts_and_asks_nothing() -> None:
    playback = replace(make_playback(), app_name="Netflix")
    poster = make_poster(make_title(release=release(10)), COMING_SOON, release(10))
    content = unknown_idle_content(playback, poster, TODAY)
    state = EngineState(choice=None, content=content, player_name=None, reported_name=None)

    with_address = build_display_view(state, _poster_url, ADDRESS)
    assert with_address.ask is not None
    assert with_address.ask.question == "What are you watching?"
    assert with_address.ask.detail.endswith(f"or open {ADDRESS}")
    assert with_address.facts == []

    without_address = build_display_view(state, _poster_url, None)
    assert without_address.ask is None
    assert without_address.facts == content.facts
    assert without_address.poster is not None


def test_dark_content_has_nothing_lit() -> None:
    content = dark_content()

    assert content.state is DisplayState.DARK
    assert content.marquee == ""
    assert content.poster is None
    assert content.facts == []
    assert content.progress is None
    assert content.message is None
    assert content.notice is None
    assert content.ask is None


def test_engine_first_minute_then_idle_poster() -> None:
    poster = make_poster(make_title(release=release(10)))
    settings = _idle_settings()
    engine = Engine(random_source=Random(1))
    engine.set_idle({PREVIOUSLY_SHOWN: [poster]}, Settings(idle=settings))
    start = NOW

    first = engine.state(start)
    assert first.content.state is DisplayState.NOTICE
    assert first.content.marquee == "Welcome"
    almost = engine.state(start + timedelta(seconds=59))
    assert almost.content.state is DisplayState.NOTICE
    after = engine.state(start + timedelta(seconds=60))
    assert after.content.state is DisplayState.IDLE
    assert after.content.marquee == "Previously shown"
    assert after.content.poster is not None
    assert after.content.poster.title == "The Last Lighthouse"


def test_engine_uses_the_shortened_first_minute_timing() -> None:
    poster = make_poster(make_title())
    engine = Engine(timing=Timing(first_minute=timedelta(seconds=5)), random_source=Random(1))
    engine.set_idle({PREVIOUSLY_SHOWN: [poster]}, Settings(idle=_idle_settings()))
    assert engine.state(START).content.state is DisplayState.NOTICE
    assert engine.state(START + timedelta(seconds=5)).content.state is DisplayState.IDLE


def test_engine_nothing_playing_can_be_dark_or_waiting_without_posters() -> None:
    dark_engine = Engine(random_source=Random(1))
    dark_engine.set_idle({}, Settings(idle=IdleSettings(kinds=())))
    assert dark_engine.state(START).content.state is DisplayState.NOTICE
    dark = dark_engine.state(START + timedelta(minutes=1))
    assert dark.content.state is DisplayState.DARK
    assert dark.content.poster is None
    assert dark.content.facts == []
    assert dark.content.message is None
    assert dark.content.notice is None

    waiting_engine = Engine(random_source=Random(1))
    waiting_engine.set_idle({}, Settings(idle=IdleSettings(kinds=(COMING_SOON,))))
    assert waiting_engine.state(START).content.state is DisplayState.NOTICE
    waiting = waiting_engine.state(START + timedelta(minutes=1))
    assert waiting.content.state is DisplayState.NOTICE
    assert waiting.content.marquee == "Welcome"
    assert waiting.content.notice is not None


def test_engine_known_title_plays_as_today_whatever_its_rating() -> None:
    engine = Engine(random_source=Random(1))
    poster = make_poster(
        make_title(20, "Night Express", certification="R", poster="/night-express.svg"),
        PREVIOUSLY_SHOWN,
    )
    engine.set_idle(
        {PREVIOUSLY_SHOWN: [poster]},
        Settings(
            idle=IdleSettings.model_validate({"kinds": (PREVIOUSLY_SHOWN,), "rating_limit": "G"})
        ),
    )
    title = make_title(20, "Night Express", certification="R", poster="/night-express.svg")
    engine.pick(title, START)
    state = engine.state(START)

    assert state.content.state is DisplayState.NOW_PLAYING
    assert state.content.marquee == "Now playing"
    assert state.content.poster is not None
    assert state.content.poster.title == "Night Express"
    assert ("Rated", "R") in state.content.facts
    assert state.content.ask is None
