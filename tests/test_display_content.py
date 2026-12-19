"""Tests for the content of each display situation."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

from display_helpers import (
    NOW,
    make_playback,
    matched,
    movie,
    pick,
    reported_episode,
    show,
)

from onesheet.display_content import (
    DisplayState,
    Notice,
    Poster,
    build_content,
)
from onesheet.playback import PlaybackState
from onesheet.playing_content import CREDITS_MESSAGE

MOVIE_PROGRESS = 64
TV_PROGRESS = 60
MANUAL_PROGRESS = 30
PAUSED_MANUAL_PROGRESS = 29


def test_detected_movie_row() -> None:
    content = build_content(
        matched(
            movie(),
            make_playback(
                position=timedelta(minutes=85),
                duration=timedelta(minutes=132),
                position_when_first_seen=timedelta(0),
            ),
        ),
        NOW,
    )
    assert content.state is DisplayState.NOW_PLAYING
    assert content.marquee == "Now playing"
    assert content.poster == Poster("/lighthouse.svg", "The Last Lighthouse")
    assert content.facts == [
        ("Started", "8:00 PM"),
        ("Ends at", "8:47 PM"),
        ("Time left", "47 min"),
        ("Rated", "PG"),
    ]
    assert content.progress == MOVIE_PROGRESS
    assert content.message is None
    assert content.notice is None


def test_detected_tv_row() -> None:
    content = build_content(
        matched(
            show(),
            make_playback(
                reported=reported_episode(),
                position=timedelta(minutes=30),
                duration=timedelta(minutes=50),
                position_when_first_seen=timedelta(0),
            ),
        ),
        NOW,
    )
    assert content.state is DisplayState.NOW_PLAYING
    assert content.marquee == "Now playing"
    assert content.poster == Poster("/hollow-orbit.svg", "Hollow Orbit")
    assert content.facts == [
        ("Season 2", "Episode 4"),
        ("Ends at", "8:20 PM"),
        ("Time left", "20 min"),
        ("Rated", "14+"),
    ]
    assert content.progress == TV_PROGRESS
    assert content.message is None
    assert content.notice is None


def test_detected_with_unknown_position_or_duration_shows_runtime_row() -> None:
    night = movie(
        "Night Express",
        runtime=timedelta(minutes=105),
        certification="R",
        poster_path="/night-express.svg",
    )
    movie_content = build_content(
        matched(night, make_playback(position=None, duration=None)),
        NOW,
    )
    assert movie_content.facts == [("Runtime", "1 h 45"), ("Rated", "R")]
    assert movie_content.progress is None
    assert movie_content.state is DisplayState.NOW_PLAYING

    show_content = build_content(
        matched(
            show(),
            make_playback(
                reported=reported_episode(),
                position=timedelta(minutes=10),
                duration=None,
            ),
        ),
        NOW,
    )
    assert show_content.facts == [("Season 2", "Episode 4"), ("Rated", "14+")]
    assert show_content.progress is None


def test_manual_pick_row() -> None:
    manual_now = datetime(2026, 12, 20, 20, 36, tzinfo=UTC)
    night = movie(
        "Night Express",
        runtime=timedelta(minutes=105),
        certification="R",
        poster_path="/night-express.svg",
    )
    picked = pick(night, picked_at=datetime(2026, 12, 20, 20, 5, tzinfo=UTC))
    content = build_content(picked, manual_now)
    assert content.state is DisplayState.NOW_PLAYING
    assert content.marquee == "Now playing"
    assert content.poster == Poster("/night-express.svg", "Night Express")
    assert content.facts == [
        ("Started", "8:05 PM"),
        ("Ends around", "9:50 PM"),
        ("Runtime", "1 h 45"),
        ("Rated", "R"),
    ]
    assert content.progress == MANUAL_PROGRESS
    assert content.message is None
    assert content.notice is None


def test_paused_detected_and_manual_rows_recalculate_end_from_now() -> None:
    paused_now = datetime(2026, 12, 20, 21, 3, tzinfo=UTC)
    paused = make_playback(
        state=PlaybackState.PAUSED,
        position=timedelta(minutes=85),
        duration=timedelta(minutes=132),
    )
    content = build_content(matched(movie(), paused), paused_now)
    assert content.state is DisplayState.INTERMISSION
    assert content.marquee == "Intermission"
    assert content.facts == [
        ("Ends at", "9:50 PM"),
        ("Time left", "47 min"),
        ("Rated", "PG"),
    ]
    assert content.progress == MOVIE_PROGRESS
    later = build_content(matched(movie(), paused), paused_now + timedelta(minutes=10))
    assert ("Ends at", "10:00 PM") in later.facts

    night = movie(
        "Night Express",
        runtime=timedelta(minutes=105),
        certification="R",
        poster_path="/night-express.svg",
    )
    picked = pick(
        night,
        picked_at=datetime(2026, 12, 20, 20, 5, tzinfo=UTC),
        paused_at=datetime(2026, 12, 20, 20, 35, tzinfo=UTC),
    )
    manual = build_content(picked, datetime(2026, 12, 20, 20, 50, tzinfo=UTC))
    assert manual.state is DisplayState.INTERMISSION
    assert manual.marquee == "Intermission"
    assert manual.facts == [
        ("Ends around", "10:05 PM"),
        ("Time left", "1 h 15"),
        ("Rated", "R"),
    ]
    assert manual.progress == PAUSED_MANUAL_PROGRESS


def test_unknown_title_row_names_the_app_or_says_something_is_playing() -> None:
    netflix = replace(make_playback(), app_name="Netflix")
    content = build_content(matched(None, netflix), NOW)
    assert content.state is DisplayState.NOTICE
    assert content.marquee == "Now playing"
    assert content.poster is None
    assert content.facts == []
    assert content.progress is None
    assert content.message == "Scan to show the poster"
    assert content.notice == Notice(
        heading="What are you watching?",
        lines=["Netflix is playing, but we can't tell what. Scan to pick the title, or open"],
        show_code=True,
    )

    unknown_app = replace(make_playback(), app_name="   ")
    other = build_content(matched(None, unknown_app), NOW)
    assert other.notice is not None
    assert other.notice.lines == [
        "Something is playing, but we can't tell what. Scan to pick the title, or open"
    ]


def test_nothing_row_uses_the_after_start_notice() -> None:
    content = build_content(None, NOW)
    assert content.state is DisplayState.NOTICE
    assert content.marquee == "Welcome"
    assert content.poster is None
    assert content.facts == []
    assert content.progress is None
    assert content.message == "The posters will be right back"
    assert content.notice == Notice(
        heading="What are you watching?",
        lines=["Pick a title or change settings from your phone. Scan, or open"],
        show_code=True,
    )


def test_started_is_only_shown_for_a_detected_title_under_two_minutes_when_first_seen() -> None:
    fresh = make_playback(position_when_first_seen=timedelta(minutes=1))
    fresh_content = build_content(matched(movie(), fresh), NOW)
    assert ("Started", "7:59 PM") in fresh_content.facts

    resumed = make_playback(position_when_first_seen=timedelta(minutes=2))
    resumed_content = build_content(matched(movie(), resumed), NOW)
    assert all(name != "Started" for name, _value in resumed_content.facts)

    unknown = make_playback(position_when_first_seen=None)
    unknown_content = build_content(matched(movie(), unknown), NOW)
    assert all(name != "Started" for name, _value in unknown_content.facts)


def test_closing_message_replaces_facts_for_a_nearly_finished_movie_only() -> None:
    nearly_done = make_playback(
        position=timedelta(minutes=127),
        duration=timedelta(minutes=132),
    )
    content = build_content(matched(movie(), nearly_done), NOW)
    assert content.message == CREDITS_MESSAGE
    assert content.facts == []
    assert content.progress is not None
    assert content.poster is not None

    tv = build_content(
        matched(
            show(),
            make_playback(
                reported=reported_episode(),
                position=timedelta(minutes=46),
                duration=timedelta(minutes=50),
            ),
        ),
        NOW,
    )
    assert tv.message is None
    assert tv.facts

    paused = build_content(
        matched(
            movie(),
            make_playback(
                state=PlaybackState.PAUSED,
                position=timedelta(minutes=128),
                duration=timedelta(minutes=132),
            ),
        ),
        NOW,
    )
    assert paused.message is None
    assert paused.facts

    manual = build_content(pick(movie()), NOW + timedelta(minutes=130))
    assert manual.message is None
    assert manual.facts


def test_title_without_poster_has_no_poster_and_uses_its_name_as_notice_heading() -> None:
    title = movie(name="Night Express", poster_path=None)
    content = build_content(matched(title, make_playback()), NOW)
    assert content.poster is None
    assert content.notice == Notice(heading="Night Express", lines=[], show_code=False)
    assert content.state is DisplayState.NOW_PLAYING
    assert content.facts
