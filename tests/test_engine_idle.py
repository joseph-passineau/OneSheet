"""Tests for the display table through the engine and an idle evening."""

from __future__ import annotations

from datetime import datetime, timedelta
from random import Random

from engine_helpers import media_entry, player_entry, receiver_entry
from idle_helpers import START, make_history, make_poster, make_title, release

from onesheet.display_content import DisplayState, Timing
from onesheet.engine import Engine
from onesheet.idle import IdleLists, IdlePoster, idle_posters
from onesheet.idle_content import ADDRESS_PLACEHOLDER
from onesheet.settings import IdleKind, IdleSettings
from onesheet.titles import Title

PREVIOUSLY_SHOWN = IdleKind.PREVIOUSLY_SHOWN
COMING_SOON = IdleKind.COMING_SOON


def _unknown_entries(engine: Engine, at: datetime) -> None:
    engine.handle(player_entry(at, "Living room TV"))
    engine.handle(receiver_entry(at, "app-netflix", "Netflix"))
    engine.handle(
        media_entry(
            at,
            media={"contentId": "netflix-1", "duration": 3600.0},
            current=10.0,
        )
    )


def test_unknown_title_without_idle_posters_shows_the_notice() -> None:
    engine = Engine(random_source=Random(1))
    engine.set_idle({}, IdleSettings(kinds=()))
    _unknown_entries(engine, START)
    engine.state(START)
    state = engine.state(START + timedelta(seconds=10))

    assert state.content.state is DisplayState.NOTICE
    assert state.content.marquee == "Now playing"
    assert state.content.poster is None
    assert state.content.ask is None
    assert state.content.notice is not None
    assert state.content.notice.heading == "What are you watching?"
    assert state.content.message == "Scan to show the poster"
    assert "Netflix is playing" in state.content.notice.lines[0]


def test_unknown_title_with_an_idle_poster_asks_the_question() -> None:
    poster_title = make_title(10, "The Last Lighthouse", certification="PG")
    poster = make_poster(poster_title, PREVIOUSLY_SHOWN)
    engine = Engine(random_source=Random(1))
    settings = IdleSettings.model_validate({"kinds": (PREVIOUSLY_SHOWN,), "rating_limit": "PG"})
    engine.set_idle({PREVIOUSLY_SHOWN: [poster]}, settings)
    _unknown_entries(engine, START)
    engine.state(START)
    state = engine.state(START + timedelta(seconds=10))

    assert state.content.state is DisplayState.IDLE
    assert state.content.marquee == "Previously shown"
    assert state.content.poster is not None
    assert state.content.poster.title == "The Last Lighthouse"
    assert state.content.ask is not None
    assert state.content.ask.question == "What are you watching?"
    assert state.content.ask.detail == (
        f"Netflix is playing. Scan to show its poster, or open {ADDRESS_PLACEHOLDER}"
    )
    assert state.content.facts == [
        ("Last played", "December 20"),
        ("Runtime", "2 h 12"),
        ("Rated", "PG"),
    ]


def _evening(
    settings: IdleSettings, night: Title
) -> tuple[dict[IdleKind, list[IdlePoster]], Title]:
    lighthouse = make_title(10, "The Last Lighthouse", certification="PG")
    paper = make_title(
        12,
        "Paper Foxes",
        certification="G",
        poster="/paper-foxes.svg",
        release=release(10),
    )
    history_titles = [make_history(lighthouse), make_history(night)]
    details = {
        (lighthouse.kind, lighthouse.tmdb_id): lighthouse,
        (night.kind, night.tmdb_id): night,
        (paper.kind, paper.tmdb_id): paper,
    }
    lists = IdleLists(coming_soon=[paper], just_released=[], details=details)
    posters = idle_posters(settings, history_titles, lists, START)
    assert [poster.title.name for poster in posters[PREVIOUSLY_SHOWN]] == ["The Last Lighthouse"]
    assert [poster.title.name for poster in posters[COMING_SOON]] == ["Paper Foxes"]
    return posters, paper


def _pick_and_stop(engine: Engine, night: Title, unknown_at: datetime) -> datetime:
    picked_at = unknown_at + timedelta(seconds=20)
    engine.pick(night, picked_at)
    picked = engine.state(picked_at)
    assert picked.content.state is DisplayState.NOW_PLAYING
    assert picked.content.marquee == "Now playing"
    assert picked.content.poster is not None
    assert picked.content.poster.title == "Night Express"
    assert ("Rated", "R") in picked.content.facts
    assert picked.content.ask is None

    stopped_at = picked_at + timedelta(seconds=10)
    engine.handle(media_entry(stopped_at, media={}, state="IDLE", current=0.0))
    engine.state(stopped_at)
    engine.end_pick()
    return stopped_at + timedelta(seconds=11)


def test_after_a_film_the_display_starts_with_a_new_poster() -> None:
    first_title = make_title(10, "The First Film", certification="G")
    second_title = make_title(11, "The Second Film", certification="G", poster="/two.svg")
    posters = [
        make_poster(first_title, PREVIOUSLY_SHOWN),
        make_poster(second_title, PREVIOUSLY_SHOWN),
    ]
    settings = IdleSettings.model_validate(
        {
            "kinds": (PREVIOUSLY_SHOWN,),
            "rating_limit": "any",
            "time_per_poster_seconds": 60,
        }
    )
    engine = Engine(
        timing=Timing(first_minute=timedelta(0)),
        random_source=Random(1),
    )
    engine.set_idle(posters, settings)
    before = engine.state(START)
    assert before.content.poster is not None
    picked_at = START + timedelta(seconds=5)
    engine.pick(make_title(20, "Night Express", certification="PG"), picked_at)
    playing = engine.state(picked_at)
    assert playing.content.state is DisplayState.NOW_PLAYING
    ended_at = picked_at + timedelta(seconds=5)
    engine.end_pick()
    after = engine.state(ended_at)
    assert after.content.state is DisplayState.IDLE
    assert after.content.poster is not None
    assert after.content.poster.title != before.content.poster.title


def test_an_evening_of_idle_posters_question_a_pick_and_back() -> None:
    settings = IdleSettings.model_validate(
        {
            "kinds": (PREVIOUSLY_SHOWN, COMING_SOON),
            "rating_limit": "PG",
            "time_per_poster_seconds": 30,
        }
    )
    night = make_title(11, "Night Express", certification="R", poster="/night-express.svg")
    posters, _paper = _evening(settings, night)
    engine = Engine(random_source=Random(7))
    engine.set_idle(posters, settings)
    assert engine.state(START).content.state is DisplayState.NOTICE
    idle = engine.state(START + timedelta(seconds=60))
    assert idle.content.state is DisplayState.IDLE
    assert idle.content.marquee == "Previously shown"
    assert idle.content.poster is not None
    assert idle.content.poster.title == "The Last Lighthouse"

    unknown_at = START + timedelta(minutes=2)
    _unknown_entries(engine, unknown_at)
    engine.state(unknown_at)
    unknown = engine.state(unknown_at + timedelta(seconds=10))
    assert unknown.content.state is DisplayState.IDLE
    assert unknown.content.ask is not None
    assert unknown.content.ask.question == "What are you watching?"

    ended_at = _pick_and_stop(engine, night, unknown_at)
    ended = engine.state(ended_at)
    assert ended.content.state is DisplayState.IDLE
    assert ended.content.ask is None
    assert ended.content.poster is not None

    seen_titles: set[str] = set()
    for step in range(1, 6):
        later = engine.state(ended_at + timedelta(seconds=31 * step))
        assert later.content.state is DisplayState.IDLE
        assert later.content.poster is not None
        seen_titles.add(later.content.poster.title)
    assert "Night Express" not in seen_titles
    assert seen_titles == {"The Last Lighthouse", "Paper Foxes"}
