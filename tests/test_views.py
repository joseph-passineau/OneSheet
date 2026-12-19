"""Tests for the display, companion and search views."""

from __future__ import annotations

from dataclasses import replace

from display_helpers import NOW, make_playback, matched, movie, pick, reported_episode, show

from onesheet.display_content import DisplayContent, DisplayState, Poster, build_content
from onesheet.engine import EngineState
from onesheet.idle_content import dark_content
from onesheet.now_playing import Choice, MatchedPlayback
from onesheet.playback import Playback, ReportedTitle
from onesheet.titles import Candidate, TitleKind
from onesheet.web.companion_view import (
    CompanionKind,
    build_companion_view,
    option_list,
)
from onesheet.web.display_view import build_display_view

COMPANION_ADDRESS = "192.0.2.10:8080"
POSTER_BASE = "https://images.test"


def poster_url(path: str, size: str) -> str:
    return f"{POSTER_BASE}/{size}{path}"


def state_for(
    choice: Choice, *, player: str | None = None, reported: str | None = None
) -> EngineState:
    return EngineState(
        choice=choice,
        content=build_content(choice, NOW),
        player_name=player,
        reported_name=reported,
    )


def test_display_view_has_full_poster_and_companion_address() -> None:
    title = replace(movie(), year=2019)
    choice = matched(title, make_playback())
    state = state_for(choice)
    view = build_display_view(state, poster_url, COMPANION_ADDRESS)

    assert view.state is state.content.state
    assert view.marquee == state.content.marquee
    assert view.poster is not None
    assert view.poster.url == "https://images.test/original/lighthouse.svg"
    assert view.poster.title == "The Last Lighthouse"
    assert view.facts == state.content.facts
    assert view.progress == state.content.progress
    assert view.companion_address == COMPANION_ADDRESS
    assert view.show_code is False
    assert view.notice is None


def _playback_with_app(app_name: str | None, reported: ReportedTitle | None) -> Playback:
    return replace(make_playback(reported=reported), app_name=app_name)


def test_display_view_code_notice_carries_address() -> None:
    choice = matched(None, _playback_with_app("Netflix", ReportedTitle(name="x")))
    state = state_for(choice, player="A player", reported="x")
    view = build_display_view(state, poster_url, COMPANION_ADDRESS)

    assert view.show_code is True
    assert view.companion_address == COMPANION_ADDRESS
    assert view.notice is not None
    assert view.notice.heading == "What are you watching?"
    assert view.notice.lines[-1].text.endswith("or open")
    assert view.notice.lines[-1].address == COMPANION_ADDRESS


def test_display_view_without_address_shows_no_network_notice() -> None:
    choice = matched(None, _playback_with_app("Netflix", ReportedTitle(name="x")))
    state = EngineState(
        choice=choice,
        content=build_content(choice, NOW),
        player_name="A player",
        reported_name="x",
    )
    view = build_display_view(state, poster_url, None)

    assert view.state is state.content.state
    assert view.marquee == "Stand by"
    assert view.poster is None
    assert view.facts == []
    assert view.progress is None
    assert view.message == "Trying again every few seconds"
    assert view.show_code is False
    assert view.companion_address is None
    assert view.notice is not None
    assert view.notice.heading == "No network connection"
    assert [line.text for line in view.notice.lines] == [
        "Check that your Wi-Fi is working.",
        "If its name or password is wrong, connect this Raspberry Pi to your router with a cable.",
    ]
    assert all(line.address is None for line in view.notice.lines)


def test_detected_companion_view_wording_and_title_details() -> None:
    title = replace(movie(), year=2019)
    playback = make_playback()
    choice = matched(title, playback)
    state = state_for(choice, player="Living room TV", reported="The Last Lighthouse")

    view = build_companion_view(state, poster_url)

    ends = dict(state.content.facts)["Ends at"]
    assert view.kind is CompanionKind.DETECTED
    assert view.title == "The Last Lighthouse"
    assert view.meta == "2019 \u00b7 2 h 12 \u00b7 PG"
    assert view.poster_url == "https://images.test/w185/lighthouse.svg"
    assert view.lines == ["Playing on Living room TV", f"Ends at {ends}"]
    assert view.hint is None


def test_manual_and_paused_companion_views() -> None:
    title = replace(movie(), year=2019)
    manual = pick(title)
    manual_state = state_for(manual)
    manual_view = build_companion_view(manual_state, poster_url)

    ends_around = dict(manual_state.content.facts)["Ends around"]
    assert manual_view.kind is CompanionKind.MANUAL
    assert manual_view.lines == ["Picked by hand", f"Ends around {ends_around}"]
    assert manual_view.hint == "This changes the display only. It doesn't control your TV."

    paused = pick(title, paused_at=NOW)
    paused_state = state_for(paused)
    paused_view = build_companion_view(paused_state, poster_url)
    left = dict(paused_state.content.facts)["Time left"]
    assert paused_view.kind is CompanionKind.PAUSED
    assert paused_view.lines == ["Intermission", f"{left} left"]
    assert paused_view.hint == manual_view.hint


def test_unknown_companion_view_words_the_sentence() -> None:
    playback = _playback_with_app("Netflix", None)
    choice = matched(None, playback)
    state = state_for(choice, player="Living room TV")
    view = build_companion_view(state, poster_url)

    assert view.kind is CompanionKind.UNKNOWN
    assert view.heading == "What are you watching?"
    assert view.lines == ["Netflix is playing on Living room TV, but it doesn't say what."]
    assert view.title is None
    assert view.poster_url is None

    no_app = matched(None, _playback_with_app(None, None))
    fallback_view = build_companion_view(state_for(no_app, player="Living room TV"), poster_url)
    assert fallback_view.lines == [
        "Something is playing on Living room TV, but it doesn't say what."
    ]


def test_near_companion_view_lists_suggestions_with_year_and_type() -> None:
    playback = _playback_with_app("Netflix", ReportedTitle(name="The Night Express"))
    suggestions = [
        Candidate(
            kind=TitleKind.MOVIE,
            tmdb_id=11,
            name="Night Express",
            original_name="Night Express",
            year=2019,
            poster_path="/night-express.svg",
        ),
        Candidate(
            kind=TitleKind.TV,
            tmdb_id=12,
            name="The Night Express to Nowhere",
            original_name="The Night Express to Nowhere",
            year=2021,
            poster_path=None,
        ),
    ]
    choice = MatchedPlayback(playback=playback, title=None, suggestions=suggestions)
    state = state_for(choice, player="Living room TV", reported="The Night Express")

    view = build_companion_view(state, poster_url)

    assert view.kind is CompanionKind.NEAR
    assert view.heading == "Is it one of these?"
    assert view.lines == [
        "Living room TV says \u201cThe Night Express\u201d. No title has exactly that name."
    ]
    assert [item.meta for item in view.suggestions] == ["Movie \u00b7 2019", "TV show \u00b7 2021"]
    assert view.suggestions[0].poster_url == "https://images.test/w185/night-express.svg"
    assert view.suggestions[1].poster_url is None


def test_nothing_companion_view_and_search_option_wording() -> None:
    view = build_companion_view(state_for(None), poster_url)
    assert view.kind is CompanionKind.NOTHING
    assert view.lines == ["Nothing is playing"]
    assert view.title is None

    options = option_list(
        [
            Candidate(
                kind=TitleKind.MOVIE,
                tmdb_id=1,
                name='Amélie & <Friends> "Quoted"',
                original_name='Amélie & <Friends> "Quoted"',
                year=None,
                poster_path="/amélie.svg",
            ),
            Candidate(
                kind=TitleKind.TV,
                tmdb_id=2,
                name="Hollow Orbit",
                original_name="Hollow Orbit",
                year=2024,
                poster_path=None,
            ),
        ],
        poster_url,
    )
    assert options[0].name == 'Amélie & <Friends> "Quoted"'
    assert options[0].meta == "Movie"
    assert options[0].poster_url == "https://images.test/w185/amélie.svg"
    assert options[1].meta == "TV show \u00b7 2024"
    assert options[1].poster_url is None


def test_show_title_meta_has_no_runtime() -> None:
    choice = matched(show(), make_playback(reported=reported_episode()))
    view = build_companion_view(state_for(choice, player="Living room TV"), poster_url)
    assert view.meta == "14+"
    assert isinstance(choice, MatchedPlayback)


def test_idle_companion_view_has_poster_title_kind_and_nothing_playing() -> None:
    content = DisplayContent(
        state=DisplayState.IDLE,
        marquee="Previously shown",
        poster=Poster("/lighthouse.svg", "The Last Lighthouse"),
        facts=[],
        progress=None,
        message=None,
        notice=None,
    )
    state = EngineState(choice=None, content=content, player_name=None, reported_name=None)
    view = build_companion_view(state, poster_url)

    assert view.kind is CompanionKind.IDLE
    assert view.title == "The Last Lighthouse"
    assert view.meta == "Previously shown"
    assert view.poster_url == "https://images.test/w185/lighthouse.svg"
    assert view.lines == ["Nothing is playing"]


def test_dark_companion_view_only_says_nothing_is_playing() -> None:
    state = EngineState(choice=None, content=dark_content(), player_name=None, reported_name=None)
    view = build_companion_view(state, poster_url)

    assert view.kind is CompanionKind.NOTHING
    assert view.title is None
    assert view.meta is None
    assert view.poster_url is None
    assert view.lines == ["Nothing is playing"]
