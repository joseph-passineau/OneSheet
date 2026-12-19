"""Tests for the idle service waking the keeper when a title starts."""

from __future__ import annotations

from datetime import datetime

from engine_helpers import T0
from idle_helpers import make_title
from runner_helpers import FakeClock

from onesheet.database import open_memory_database
from onesheet.display_content import build_content
from onesheet.engine import Engine, EngineState
from onesheet.history import History
from onesheet.now_playing import ManualPick
from onesheet.settings import SettingsStore
from onesheet.web.idle_service import IdleService

TWO_WAKES = 2


class FakeKeeper:
    def __init__(self) -> None:
        self.wakes = 0

    def notify_change(self) -> None:
        self.wakes += 1


def _state(choice: ManualPick | None, now: datetime) -> EngineState:
    return EngineState(
        choice=choice,
        content=build_content(None, now),
        player_name=None,
        reported_name=None,
    )


def test_a_title_that_starts_wakes_the_keeper() -> None:
    connection = open_memory_database()
    try:
        clock = FakeClock(T0)
        service = IdleService(
            Engine(),
            History(connection),
            SettingsStore(connection),
            clock,
        )
        keeper = FakeKeeper()
        service.poster_keeper = keeper  # type: ignore[assignment]
        title = make_title(10, "The Last Lighthouse", poster="/a.jpg")
        playing = ManualPick(title=title, picked_at=T0)
        service.on_state(_state(None, T0), T0)
        service.on_state(_state(playing, T0), T0)
        service.on_state(_state(playing, T0), T0)
        assert keeper.wakes == 1
        paused = ManualPick(title=title, picked_at=T0, paused_at=T0)
        service.on_state(_state(paused, T0), T0)
        assert keeper.wakes == 1
        service.on_state(_state(None, T0), T0)
        assert keeper.wakes == TWO_WAKES
    finally:
        connection.close()
