"""Tests for the display notices and phone presence during first setup."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from display_helpers import NOW, make_playback, matched, movie

from onesheet.display_content import build_content
from onesheet.engine import Engine, EngineState
from onesheet.settings import IdleSettings, Settings
from onesheet.web.display_view import DisplaySetup, build_display_view
from onesheet.web.setup_routes import CompanionPresence

ADDRESS = "192.0.2.10:8080"


def _poster_url(path: str, size: str) -> str:
    return f"https://images.test/{size}{path}"


class FakeClock:
    def __init__(self, now: datetime = NOW) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


def _playing_state() -> EngineState:
    choice = matched(movie(), make_playback())
    return EngineState(
        choice=choice,
        content=build_content(choice, NOW),
        player_name="Living room TV",
        reported_name="The Last Lighthouse",
    )


def test_before_setup_done_without_a_phone_shows_the_setup_code_even_while_playing() -> None:
    view = build_display_view(
        _playing_state(),
        _poster_url,
        ADDRESS,
        setup=DisplaySetup(done=False, phone_present=False),
    )
    assert view.state.value == "notice"
    assert view.marquee == "Welcome"
    assert view.poster is None
    assert view.show_code is True
    assert view.message == "Scan with your phone's camera"
    assert view.notice is not None
    assert view.notice.heading == "Set up your display"
    assert [line.text for line in view.notice.lines] == [
        "Use a phone on the same Wi-Fi network, or open"
    ]
    assert view.notice.lines[0].address == ADDRESS


def test_before_setup_done_with_a_phone_shows_almost_showtime() -> None:
    view = build_display_view(
        _playing_state(),
        _poster_url,
        ADDRESS,
        setup=DisplaySetup(done=False, phone_present=True),
    )
    assert view.marquee == "Welcome"
    assert view.poster is None
    assert view.show_code is False
    assert view.message == "The show starts when you're done"
    assert view.notice is not None
    assert view.notice.heading == "Almost showtime"
    assert [line.text for line in view.notice.lines] == ["Finish the setup on your phone."]
    assert view.notice.lines[0].address is None


def test_before_setup_done_without_network_shows_the_no_network_notice() -> None:
    for phone_present in (False, True):
        view = build_display_view(
            _playing_state(),
            _poster_url,
            None,
            setup=DisplaySetup(done=False, phone_present=phone_present),
        )
        assert view.marquee == "Stand by"
        assert view.poster is None
        assert view.show_code is False
        assert view.message == "Trying again every few seconds"
        assert view.notice is not None
        assert view.notice.heading == "No network connection"


def test_a_phone_counts_while_open_and_for_two_minutes_after() -> None:
    clock = FakeClock()
    presence = CompanionPresence(clock)
    assert presence.is_present() is False

    presence.opened()
    assert presence.is_present() is True
    clock.now += timedelta(minutes=5)
    assert presence.is_present() is True

    presence.closed()
    closed_at = clock.now
    assert presence.is_present(closed_at + timedelta(minutes=1, seconds=59)) is True
    assert presence.is_present(closed_at + timedelta(minutes=2)) is False


def test_another_open_phone_keeps_the_code_away_until_it_closes() -> None:
    clock = FakeClock()
    presence = CompanionPresence(clock)
    presence.opened()
    presence.opened()
    clock.now += timedelta(minutes=1)
    presence.closed()
    assert presence.is_present(clock.now + timedelta(minutes=10)) is True
    presence.closed()
    closed_at = clock.now
    assert presence.is_present(closed_at + timedelta(seconds=119)) is True
    assert presence.is_present(closed_at + timedelta(seconds=120)) is False


def test_setup_ends_with_restarting_the_usual_first_minute() -> None:
    engine = Engine()
    engine.set_idle([], Settings(idle=IdleSettings(kinds=())))
    start = datetime(2026, 12, 20, 19, 30, tzinfo=UTC)
    engine.state(start)
    later = start + timedelta(minutes=2)
    assert engine.state(later).content.state.value == "dark"
    engine.restart_first_minute(later)
    again = engine.state(later)
    assert again.content.state.value == "notice"
    assert again.content.notice is not None
    assert again.content.notice.heading == "What are you watching?"
