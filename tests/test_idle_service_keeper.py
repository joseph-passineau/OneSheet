"""Tests for the idle service waking the keeper when a title starts."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pytest
from engine_helpers import T0
from idle_helpers import make_title
from poster_keeper_helpers import ImageServer, make_keeper
from runner_helpers import FakeClock

from onesheet.database import open_memory_database
from onesheet.display_content import Timing, build_content
from onesheet.engine import Engine, EngineState
from onesheet.history import History
from onesheet.now_playing import ManualPick
from onesheet.play_counter import PlayCounter
from onesheet.settings import SettingsStore
from onesheet.web.idle_service import IdleService

TWO_WAKES = 2


def _state(choice: ManualPick | None, now: datetime) -> EngineState:
    return EngineState(
        choice=choice,
        content=build_content(None, now),
        player_name=None,
        reported_name=None,
    )


def test_a_film_is_not_counted_in_history_before_setup_is_done() -> None:
    connection = open_memory_database()
    try:
        timing = Timing(first_minute=timedelta(0), play_minimum=timedelta(seconds=1))
        engine = Engine(timing=timing)
        title = make_title(10, "The Last Lighthouse", poster="/a.jpg")
        engine.pick(title, T0)
        history = History(connection)
        service = IdleService(engine, history, SettingsStore(connection), FakeClock(T0))
        service.play_counter = PlayCounter(timing)
        service.setup_done = False
        service.on_state(engine.state(T0), T0)
        later = T0 + timedelta(seconds=2)
        service.on_state(engine.state(later), later)
        assert service.playing_title is None
        assert service.play_counter.current_title is None
        assert history.titles() == []
    finally:
        connection.close()


def test_a_title_that_starts_wakes_the_keeper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    connection = open_memory_database()
    clock = FakeClock(T0)
    keeper, _store, client = make_keeper(
        tmp_path,
        ImageServer(clock),
        playing=lambda: None,
        idle=lambda: [],
    )
    try:
        service = IdleService(
            Engine(),
            History(connection),
            SettingsStore(connection),
            clock,
        )
        wakes: list[int] = []
        monkeypatch.setattr(keeper, "notify_change", lambda: wakes.append(1))
        service.poster_keeper = keeper
        title = make_title(10, "The Last Lighthouse", poster="/a.jpg")
        playing = ManualPick(title=title, picked_at=T0)
        service.on_state(_state(None, T0), T0)
        service.on_state(_state(playing, T0), T0)
        service.on_state(_state(playing, T0), T0)
        assert len(wakes) == 1
        paused = ManualPick(title=title, picked_at=T0, paused_at=T0)
        service.on_state(_state(paused, T0), T0)
        assert len(wakes) == 1
        service.on_state(_state(None, T0), T0)
        assert len(wakes) == TWO_WAKES
    finally:
        client.close()
        connection.close()
