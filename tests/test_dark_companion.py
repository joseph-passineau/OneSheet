"""Tests for the companion's dark-screen wording and display protection fields."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime

from onesheet.darkness import DarkReason
from onesheet.display_content import DisplayState, Notice, Poster, build_content
from onesheet.engine import EngineState
from onesheet.idle_content import dark_content
from onesheet.settings import ProtectionSettings, Settings
from onesheet.web.companion_view import CompanionKind, build_companion_view
from onesheet.web.display_view import build_display_view

COMPANION_ADDRESS = "192.0.2.10:8080"
NOW = datetime(2026, 12, 20, 20, 0, tzinfo=UTC)


def _poster_url(path: str, size: str) -> str:
    return f"https://images.test/{size}{path}"


def _dark_state(reason: DarkReason | None) -> EngineState:
    return EngineState(
        choice=None,
        content=dark_content(),
        player_name=None,
        reported_name=None,
        dark_reason=reason,
    )


def test_a_dark_night_screen_says_until_what_time_and_can_light_up() -> None:
    state = _dark_state(DarkReason.NIGHT)
    view = build_companion_view(state, _poster_url, Settings())
    assert view.kind is CompanionKind.NOTHING
    assert view.lines == [
        "Nothing is playing",
        "The screen is dark until 7 AM.",
    ]
    assert view.can_light_up is True


def test_a_dark_quiet_screen_says_how_long_without_a_title() -> None:
    state = _dark_state(DarkReason.QUIET)
    hours = build_companion_view(
        state,
        _poster_url,
        Settings(protection=ProtectionSettings(night=False, dark_after_minutes=120)),
    )
    minutes = build_companion_view(
        state,
        _poster_url,
        Settings(protection=ProtectionSettings(night=False, dark_after_minutes=30)),
    )
    assert hours.lines == [
        "Nothing is playing",
        "The screen went dark after 2 hours without a title.",
    ]
    assert minutes.lines == [
        "Nothing is playing",
        "The screen went dark after 30 minutes without a title.",
    ]
    assert hours.can_light_up is True


def test_a_screen_dark_without_any_kind_only_says_nothing_is_playing() -> None:
    view = build_companion_view(
        _dark_state(None),
        _poster_url,
        Settings(),
    )
    assert view.kind is CompanionKind.NOTHING
    assert view.lines == ["Nothing is playing"]
    assert view.can_light_up is False


def test_display_view_carries_shift_and_dimmed_and_the_title_poster() -> None:
    state = EngineState(
        choice=None,
        content=replace(
            build_content(None, NOW),
            state=DisplayState.IDLE,
            marquee="Previously shown",
            poster=Poster("/a.jpg", "A Film"),
            facts=[],
            progress=None,
            message=None,
            notice=None,
            ask=None,
            shift=False,
            dimmed=True,
        ),
        player_name=None,
        reported_name=None,
    )
    view = build_display_view(state, _poster_url, COMPANION_ADDRESS)
    assert view.shift is False
    assert view.dimmed is True
    assert view.poster is not None
    assert view.poster.url == "https://images.test/original/a.jpg"

    notice = EngineState(
        choice=None,
        content=replace(
            build_content(None, NOW),
            notice=Notice(heading="No", lines=["Line"], show_code=True),
        ),
        player_name=None,
        reported_name=None,
    )
    no_network = build_display_view(notice, _poster_url, None)
    assert no_network.state is DisplayState.NOTICE
    assert no_network.poster is None
