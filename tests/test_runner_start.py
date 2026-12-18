"""Tests for recording an entry while the runner is starting."""

from __future__ import annotations

import asyncio
import threading
from contextlib import suppress

import pytest
from engine_helpers import T0
from runner_helpers import FakeClock, StaticCatalog

from onesheet.cast.entries import Entry, Kind
from onesheet.engine import Engine
from onesheet.runner import Runner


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

    async def fake_wait_for(awaitable: object, timeout: float) -> bool:
        timeouts.append(timeout)
        close = getattr(awaitable, "close", None)
        if close is not None:
            close()
        raise StopRunnerError()

    monkeypatch.setattr(asyncio, "wait_for", fake_wait_for)

    async def scenario() -> None:
        runner = Runner(Engine(), StaticCatalog({}, {}), FakeClock())
        with pytest.raises(StopRunnerError):
            await runner.run()

    asyncio.run(scenario())
    assert timeouts == [1.0]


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
