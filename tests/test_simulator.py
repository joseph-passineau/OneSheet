"""Tests for the simulator scenarios, sources, catalog and command."""

from __future__ import annotations

import io
import threading
from datetime import datetime, timedelta

import pytest
from engine_helpers import T0

from onesheet.cast.entries import Entry, Kind
from onesheet.display_content import DisplayState
from onesheet.engine import Engine, EngineState
from onesheet.match_command import MISSING_TOKEN_MESSAGE
from onesheet.matching import find_match
from onesheet.simulator.catalog import HOLLOW_ORBIT, NIGHT_EXPRESS, SimulatorCatalog
from onesheet.simulator.command import main as simulator_main
from onesheet.simulator.offline import simulator_poster_url
from onesheet.simulator.scenarios import SCENARIO_BY_ID, SCENARIOS
from onesheet.simulator.source import SimulatedSource, retime_recording
from onesheet.titles import TitleKind
from onesheet.tmdb_parsing import CatalogError
from onesheet.web.companion_view import build_companion_view
from onesheet.web.display_view import DisplayView, build_display_view

COMPANION_ADDRESS = "192.0.2.10:8080"


def apply_scenario(scenario_id: str, start: datetime = T0) -> Engine:
    engine = Engine()
    catalog = SimulatorCatalog()
    entries = SCENARIO_BY_ID[scenario_id].build(start)
    for entry in entries:
        engine.handle(entry)
        resolve_requests(engine, catalog, entry.time)
    return engine


def resolve_requests(engine: Engine, catalog: SimulatorCatalog, now: datetime) -> None:
    for request in engine.match_requests(now):
        duration = (
            timedelta(minutes=request.duration_minutes)
            if request.duration_minutes is not None
            else None
        )
        result = find_match(request.reported, duration, catalog)
        engine.match_finished(request, result, now)


def display_view(scenario_id: str, seconds: int = 0) -> tuple[EngineState, DisplayView]:
    engine = apply_scenario(scenario_id)
    last_time = SCENARIO_BY_ID[scenario_id].build(T0)[-1].time
    engine.state(last_time)
    state = engine.state(last_time + timedelta(seconds=seconds))
    return state, build_display_view(state, simulator_poster_url, COMPANION_ADDRESS)


def test_film_scenarios_have_the_expected_display_views() -> None:
    start_state, start = display_view("film-from-start")
    assert start.state is DisplayState.NOW_PLAYING
    assert start.marquee == "Now playing"
    assert start.poster is not None
    assert start.poster.url == "/simulator/posters/last-lighthouse.svg"
    assert start.poster.title == "The Last Lighthouse"
    assert ("Started", "7:30 PM") in start.facts

    _middle_state, middle = display_view("film-in-middle")
    assert middle.poster == start.poster
    assert middle.progress is not None and middle.progress > 0
    assert ("Started", "7:30 PM") not in middle.facts

    _paused_state, paused = display_view("paused")
    assert paused.state is DisplayState.INTERMISSION
    assert paused.marquee == "Intermission"
    assert paused.poster == start.poster

    _end_state, nearly = display_view("nearly-finished")
    assert nearly.state is DisplayState.NOW_PLAYING
    assert nearly.message == "Please remain seated for the credits"
    assert nearly.poster == start.poster
    assert start_state.content.poster is not None


def test_tv_episode_scenarios_have_the_expected_display_views() -> None:
    _state, episode = display_view("tv-episode")
    assert episode.poster is not None
    assert episode.poster.url == "/simulator/posters/hollow-orbit.svg"
    assert ("Season 2", "Episode 4") in episode.facts

    _next_state, next_episode = display_view("next-episode")
    assert next_episode.state is DisplayState.NOW_PLAYING
    assert next_episode.poster is not None
    assert next_episode.poster.title == "Hollow Orbit"
    assert ("Season 2", "Episode 5") in next_episode.facts


def test_next_episode_gap_never_shows_welcome() -> None:
    engine = Engine()
    catalog = SimulatorCatalog()
    entries = SCENARIO_BY_ID["next-episode"].build(T0)
    stop_at = T0 + timedelta(seconds=1)
    next_at = stop_at + timedelta(seconds=5)
    for entry in entries:
        if entry.time >= stop_at:
            break
        engine.handle(entry)
        resolve_requests(engine, catalog, entry.time)
    engine.state(T0)
    for entry in entries:
        if entry.time != stop_at:
            continue
        engine.handle(entry)
    for at in (stop_at, stop_at + timedelta(seconds=2), stop_at + timedelta(seconds=5)):
        state = engine.state(at)
        view = build_display_view(state, simulator_poster_url, COMPANION_ADDRESS)
        assert view.poster is not None
        assert view.poster.title == "Hollow Orbit"
        assert view.notice is None
    for entry in entries:
        if entry.time != next_at:
            continue
        engine.handle(entry)
        resolve_requests(engine, catalog, entry.time)
    final_state = engine.state(next_at)
    final = build_display_view(final_state, simulator_poster_url, COMPANION_ADDRESS)
    assert final.poster is not None
    assert ("Season 2", "Episode 5") in final.facts


def test_unknown_near_two_players_and_nothing_display_views() -> None:
    _unknown_state, unknown = display_view("unknown-title", seconds=10)
    assert unknown.state is DisplayState.NOTICE
    assert unknown.marquee == "Now playing"
    assert unknown.notice is not None
    assert "Netflix is playing" in unknown.notice.lines[0].text
    assert unknown.show_code is True
    assert unknown.notice.lines[-1].address == COMPANION_ADDRESS

    near_state, near = display_view("near-match", seconds=10)
    assert near.state is DisplayState.NOTICE
    assert near.notice is not None
    assert "Example Movies is playing" in near.notice.lines[0].text
    companion = build_companion_view(near_state, simulator_poster_url)
    assert companion.kind.value == "near"
    assert companion.suggestions[0].name == "Night Express"

    _two_state, two = display_view("two-players")
    assert two.poster is not None
    assert two.poster.title == "Hollow Orbit"
    assert ("Season 2", "Episode 4") in two.facts

    _nothing_state, nothing = display_view("nothing")
    assert nothing.marquee == "Welcome"
    assert nothing.message == "The posters will be right back"


def test_simulated_source_plays_scenario_entries() -> None:
    entries = SCENARIO_BY_ID["film-from-start"].build(T0)
    recorded: list[Entry] = []
    done = threading.Event()
    second = threading.Event()

    def record(entry: Entry) -> None:
        recorded.append(entry)
        if len(recorded) == len(entries):
            done.set()

    nothing_count = len(SCENARIO_BY_ID["nothing"].build(T0))

    def record_all(entry: Entry) -> None:
        record(entry)
        if len(recorded) == len(entries) + nothing_count:
            second.set()

    with SimulatedSource(record_all, lambda: T0) as source:
        source.play_scenario("film-from-start")
        assert done.wait(5)
        source.play_scenario("nothing")
        assert second.wait(5)
    assert recorded[: len(entries)] == entries
    assert recorded[-1].kind is Kind.MESSAGE


def test_retime_recording_moves_to_today_and_caps_pauses() -> None:
    start = T0
    entries = [
        Entry(T0 - timedelta(days=3, hours=2), Kind.PLAYER, "p1", {"name": "A"}),
        Entry(T0 - timedelta(days=3, hours=1, minutes=59, seconds=59), Kind.MESSAGE, "p1", {}),
        Entry(T0 - timedelta(days=3, hours=1), Kind.NOTE, "p1", {"text": "long pause"}),
        Entry(T0 - timedelta(days=3, hours=2), Kind.ERROR, "p1", {"text": "backwards"}),
    ]
    retimed = retime_recording(entries, start)
    assert retimed[0].time == start
    assert retimed[1].time - retimed[0].time == timedelta(seconds=1)
    assert retimed[2].time - retimed[1].time == timedelta(seconds=5)
    assert retimed[3].time == retimed[2].time
    assert [entry.data for entry in retimed] == [entry.data for entry in entries]


def test_simulator_catalog_search_and_details() -> None:
    catalog = SimulatorCatalog()
    assert catalog.search("", None) == []
    night = catalog.search("night", TitleKind.MOVIE)
    assert [candidate.name for candidate in night] == ["Night Express"]
    near = catalog.search("The Night Express", None)
    assert any(candidate.tmdb_id == NIGHT_EXPRESS.tmdb_id for candidate in near)
    assert catalog.search("hollow", TitleKind.TV)[0].tmdb_id == HOLLOW_ORBIT.tmdb_id
    assert catalog.details(TitleKind.TV, HOLLOW_ORBIT.tmdb_id) == HOLLOW_ORBIT
    with pytest.raises(CatalogError):
        catalog.details(TitleKind.MOVIE, 9999)


def test_real_titles_without_token_uses_the_match_command_message() -> None:
    output = io.StringIO()
    code = simulator_main(["--real-titles"], env={}, stdout=output)
    assert code == 1
    assert output.getvalue().strip() == MISSING_TOKEN_MESSAGE


def test_every_scenario_builds_entries() -> None:
    for scenario in SCENARIOS:
        entries = scenario.build(T0)
        assert entries
        assert all(entry.time.tzinfo is not None for entry in entries)
