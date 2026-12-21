"""Tests for recording an entry while the runner is starting."""

from __future__ import annotations

import asyncio
import logging
import threading
from contextlib import suppress

import pytest
from engine_helpers import T0, media_entry, player_entry, receiver_entry
from runner_helpers import FakeClock, StaticCatalog, wait_for_state

from onesheet.cast.entries import Entry, Kind
from onesheet.engine import Engine, EngineState
from onesheet.runner import Runner
from onesheet.simulator.catalog import SimulatorCatalog


class WaitingEngine(Engine):
    def __init__(self) -> None:
        super().__init__()
        self.entries: list[Entry] = []
        self.done = threading.Event()

    def handle(self, entry: Entry) -> None:
        self.entries.append(entry)
        super().handle(entry)
        self.done.set()


class StopRunnerError(Exception):
    pass


def test_refresh_waits_one_second_between_checks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    timeouts: list[float] = []

    def fake_timeout(seconds: float) -> None:
        timeouts.append(seconds)
        raise StopRunnerError()

    monkeypatch.setattr(asyncio, "timeout", fake_timeout)

    async def scenario() -> None:
        runner = Runner(Engine(), StaticCatalog({}, {}), FakeClock())
        with pytest.raises(StopRunnerError):
            await runner.run()

    asyncio.run(scenario())
    assert timeouts == [1.0]


@pytest.mark.parametrize("steps_after_change", [1, 2, 3])
def test_a_stop_is_not_lost_when_a_change_arrives_at_the_same_moment(
    steps_after_change: int,
) -> None:
    """asyncio.wait_for can lose this cancellation; asyncio.timeout does not."""

    async def scenario() -> bool:
        runner = Runner(Engine(), StaticCatalog({}, {}), FakeClock())
        task = asyncio.create_task(runner.run())
        while not runner.ready.is_set():
            await asyncio.sleep(0)
        for _ in range(5):
            await asyncio.sleep(0)
        runner.notify_change()
        for _ in range(steps_after_change):
            await asyncio.sleep(0)
        task.cancel()
        await asyncio.wait({task}, timeout=2)
        stopped = task.done()
        task.cancel()
        return stopped

    assert asyncio.run(scenario())


def test_early_entry_failure_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    class FailingEngine(Engine):
        def handle(self, entry: Entry) -> None:
            raise RuntimeError("early failure")

    runner = Runner(FailingEngine(), StaticCatalog({}, {}), FakeClock())
    runner.record(Entry(time=T0, kind=Kind.NOTE, player=None, data={"text": "x"}))

    async def run_runner() -> None:
        async with asyncio.timeout(5):
            await runner.run()

    with caplog.at_level(logging.ERROR), pytest.raises(RuntimeError, match="early failure"):
        asyncio.run(run_runner())
    assert "The runner failed" in caplog.text


class HeldLock:
    def __init__(self) -> None:
        self.inner = threading.Lock()
        self.record_waiting = threading.Event()
        self.allow_record = threading.Event()

    def __enter__(self) -> HeldLock:
        if threading.current_thread().name == "held-record":
            self.record_waiting.set()
            assert self.allow_record.wait(5)
        self.inner.acquire()
        return self

    def __exit__(self, *_exc_info: object) -> None:
        self.inner.release()


def test_player_and_film_recorded_before_runner_starts_are_displayed() -> None:
    engine = Engine()
    runner = Runner(engine, SimulatorCatalog(), FakeClock())
    entries = [player_entry(T0, "Living room TV"), receiver_entry(T0), media_entry(T0)]

    def record_entries() -> None:
        for item in entries:
            runner.record(item)

    thread = threading.Thread(target=record_entries)
    thread.start()
    thread.join(5)

    async def scenario() -> EngineState:
        task = asyncio.create_task(runner.run())
        try:
            return await wait_for_state(
                runner.display,
                lambda state: (
                    state.content.poster is not None
                    and state.content.poster.title == "The Last Lighthouse"
                ),
            )
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    state = asyncio.run(scenario())
    assert state.player_name == "Living room TV"
    assert state.content.poster is not None
    assert state.content.poster.title == "The Last Lighthouse"


def test_entry_recorded_while_runner_starts_is_not_lost(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = WaitingEngine()
    runner = Runner(engine, StaticCatalog({}, {}), FakeClock())
    locked = HeldLock()
    monkeypatch.setattr(runner, "_early_lock", locked)
    entry = Entry(time=T0, kind=Kind.NOTE, player=None, data={"text": "early"})

    async def scenario() -> bool:
        thread = threading.Thread(
            target=runner.record,
            args=(entry,),
            name="held-record",
        )
        thread.start()
        assert await asyncio.to_thread(locked.record_waiting.wait, 5)
        task = asyncio.create_task(runner.run())
        while not runner.ready.is_set():
            await asyncio.sleep(0)
        locked.allow_record.set()
        thread.join(5)
        if not engine.done.is_set():
            await asyncio.to_thread(engine.done.wait, 1)
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        return engine.done.is_set()

    assert asyncio.run(scenario())
    assert engine.entries == [entry]
