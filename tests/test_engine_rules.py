"""Tests for the connection grace period and the manual pick snapshot."""

from __future__ import annotations

from datetime import timedelta

from engine_helpers import (
    LIGHTHOUSE,
    NIGHT_EXPRESS,
    PLAYER,
    T0,
    connection_entry,
    media_entry,
    resolve_film,
    start_film,
)

from onesheet.display_content import DisplayState
from onesheet.engine import Engine
from onesheet.now_playing import ManualPick


def test_lost_player_holds_until_two_minutes_then_settles_for_ten_seconds() -> None:
    engine = Engine()
    start_film(engine)
    resolve_film(engine)
    assert engine.state(T0).content.poster is not None
    lost = T0 + timedelta(seconds=1)
    engine.handle(connection_entry(lost, "DISCONNECTED"))
    assert engine.state(lost).content.poster is not None
    assert engine.state(lost + timedelta(seconds=60)).content.poster is not None
    before = engine.state(lost + timedelta(seconds=119))
    assert before.content.poster is not None
    at_two = engine.state(lost + timedelta(seconds=120))
    assert at_two.content.poster is not None
    held = engine.state(lost + timedelta(seconds=129))
    assert held.content.poster is not None
    stopped = engine.state(lost + timedelta(seconds=130))
    assert stopped.content.state is DisplayState.NOTICE
    assert stopped.content.marquee == "Welcome"


def test_pick_snapshot_comes_from_settled_playbacks() -> None:
    engine = Engine()
    start_film(engine)
    resolve_film(engine)
    assert engine.state(T0).content.poster is not None
    stop_time = T0 + timedelta(seconds=1)
    engine.handle(media_entry(stop_time, media={}, state="IDLE"))
    assert engine.state(stop_time + timedelta(seconds=2)).content.poster is not None

    pick_time = stop_time + timedelta(seconds=5)
    engine.pick(NIGHT_EXPRESS, pick_time)
    picked = engine.state(pick_time)
    assert isinstance(picked.choice, ManualPick)
    assert picked.choice.player_snapshot == {PLAYER: LIGHTHOUSE}

    back_time = stop_time + timedelta(seconds=6)
    engine.handle(media_entry(back_time))
    returned = engine.state(back_time)
    assert isinstance(returned.choice, ManualPick)
