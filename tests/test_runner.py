"""Tests for the runner's threads, publishing and failures."""

from __future__ import annotations

import asyncio
import logging
import threading
from datetime import UTC, datetime, timedelta

import pytest
from engine_helpers import T0, media_entry
from runner_helpers import (
    TOTAL_RECORDINGS,
    ExplodingCatalog,
    FakeClock,
    RecordingEngine,
    StaticCatalog,
    TickingEngine,
    player_entries,
    preloaded_film_engine,
    stop_runner,
    wait_for_state,
)

from onesheet.cast.entries import Entry, Kind
from onesheet.display_content import DisplayState
from onesheet.engine import Engine
from onesheet.runner import Runner

PLAYERS_IN_BARRIER = 4
RECORDINGS_PER_PLAYER = TOTAL_RECORDINGS // PLAYERS_IN_BARRIER
SECOND_PLAYER = "00000000-0000-0000-0000-000000000002"


def test_barrier_keeps_the_order_of_each_player() -> None:
    async def scenario() -> None:
        engine = RecordingEngine()
        runner = Runner(engine, StaticCatalog({}, {}), FakeClock())
        task = asyncio.create_task(runner.run())
        first = await anext(runner.display.listen())
        assert first.content.marquee == "Welcome"
        engine.done = asyncio.Event()
        players = [f"00000000-0000-0000-0000-{number:012d}" for number in range(PLAYERS_IN_BARRIER)]

        def record_player(player: str) -> None:
            for value in range(RECORDINGS_PER_PLAYER):
                entry = Entry(time=T0, kind=Kind.NOTE, player=player, data={"value": value})
                runner.record(entry)

        threads = [threading.Thread(target=record_player, args=(player,)) for player in players]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        await asyncio.wait_for(engine.done.wait(), 5)
        assert engine.total == TOTAL_RECORDINGS
        for player in players:
            assert engine.seen[player] == list(range(RECORDINGS_PER_PLAYER))
        await stop_runner(task)

    asyncio.run(scenario())


def test_close_feeds_ends_both_feed_iterators() -> None:
    async def scenario() -> None:
        runner = Runner(Engine(), StaticCatalog({}, {}), FakeClock())
        display = runner.display.listen()
        companion = runner.companion.listen()
        waiting_display = asyncio.create_task(anext(display))
        waiting_companion = asyncio.create_task(anext(companion))
        await asyncio.sleep(0)
        runner.close_feeds()
        with pytest.raises(StopAsyncIteration):
            await asyncio.wait_for(waiting_display, 1)
        with pytest.raises(StopAsyncIteration):
            await asyncio.wait_for(waiting_companion, 1)

    asyncio.run(scenario())


def test_record_after_the_loop_closed_does_nothing() -> None:
    class CountingEngine(Engine):
        def __init__(self) -> None:
            super().__init__()
            self.entries: list[Entry] = []

        def handle(self, entry: Entry) -> None:
            self.entries.append(entry)
            super().handle(entry)

    async def scenario() -> tuple[Runner, CountingEngine]:
        engine = CountingEngine()
        runner = Runner(engine, StaticCatalog({}, {}), FakeClock())
        asyncio.create_task(runner.run())
        stream = runner.display.listen()
        await anext(stream)
        await stream.aclose()
        return runner, engine

    runner, engine = asyncio.run(scenario())
    before = list(engine.entries)
    runner.record(Entry(time=T0, kind=Kind.NOTE, player=None, data={"text": "late"}))
    assert engine.entries == before


def test_after_a_change_publishes_to_display_and_companion() -> None:
    async def scenario() -> None:
        clock = FakeClock()
        engine = Engine()
        preloaded_film_engine(engine, clock)
        runner = Runner(engine, StaticCatalog({}, {}), FakeClock())
        task = asyncio.create_task(runner.run())
        display = runner.display.listen()
        companion = runner.companion.listen()
        assert (await anext(display)).content.state is DisplayState.NOW_PLAYING
        assert (await anext(companion)).content.state is DisplayState.NOW_PLAYING

        pause_time = clock.now + timedelta(minutes=1)
        clock.now = pause_time
        runner.record(media_entry(pause_time, state="PAUSED", current=60.0))
        changed_display = await wait_for_state(
            runner.display, lambda state: state.content.state is DisplayState.INTERMISSION
        )
        changed_companion = await wait_for_state(
            runner.companion, lambda state: state.content.state is DisplayState.INTERMISSION
        )
        assert changed_display.content.marquee == "Intermission"
        assert changed_companion.content.marquee == "Intermission"
        await stop_runner(task, display, companion)

    asyncio.run(scenario())


def test_refreshes_at_least_once_per_second_even_without_entries() -> None:
    async def scenario() -> None:
        clock = FakeClock(datetime(2026, 12, 20, 19, 30, tzinfo=UTC))
        runner = Runner(TickingEngine(), StaticCatalog({}, {}), clock)
        task = asyncio.create_task(runner.run())
        stream = runner.display.listen()
        first = await anext(stream)
        first_label = first.content.marquee
        clock.now = clock.now + timedelta(seconds=1)
        second = await anext(stream)
        assert second.content.marquee != first_label
        await stop_runner(task, stream)

    asyncio.run(scenario())


def test_entry_error_is_logged_and_stops_the_runner(
    caplog: pytest.LogCaptureFixture,
) -> None:
    class RisingEngine(Engine):
        def handle(self, entry: Entry) -> None:
            raise RuntimeError("handle failed")

    async def scenario() -> None:
        runner = Runner(RisingEngine(), StaticCatalog({}, {}), FakeClock())
        task = asyncio.create_task(runner.run())
        await asyncio.to_thread(runner.ready.wait, 5)
        stream = runner.display.listen()
        await anext(stream)
        runner.record(Entry(time=T0, kind=Kind.NOTE, player=None, data={"text": "x"}))
        with pytest.raises(RuntimeError, match="handle failed"):
            await asyncio.wait_for(task, 5)
        with pytest.raises(StopAsyncIteration):
            await anext(stream)

    with caplog.at_level(logging.ERROR):
        asyncio.run(scenario())
    assert "The runner failed" in caplog.text


def test_runner_failure_is_logged_and_closes_the_feeds(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def scenario() -> None:
        clock = FakeClock()
        engine = Engine()
        preloaded_film_engine(engine, clock)
        for entry in player_entries(clock.now, SECOND_PLAYER, "Second Film"):
            engine.handle(entry)
        runner = Runner(engine, ExplodingCatalog(), clock)
        stream = runner.display.listen()
        task = asyncio.create_task(runner.run())
        assert (await anext(stream)).content.state is DisplayState.NOW_PLAYING
        with pytest.raises(RuntimeError, match="catalog blew up"):
            await asyncio.wait_for(task, 5)
        with pytest.raises(StopAsyncIteration):
            await anext(stream)

    with caplog.at_level(logging.ERROR):
        asyncio.run(scenario())
    assert "The runner failed" in caplog.text
