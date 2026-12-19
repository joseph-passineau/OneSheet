"""Tests for running blocking work in daemon threads."""

from __future__ import annotations

import asyncio
import threading

import pytest

from onesheet.background import notify_wakeup, run_in_daemon


def test_daemon_call_returns_a_result_and_passes_errors() -> None:
    async def scenario() -> None:
        assert await run_in_daemon(lambda: "result") == "result"

        def fail() -> int:
            raise RuntimeError("boom")

        with pytest.raises(RuntimeError, match="boom"):
            await run_in_daemon(fail)

    asyncio.run(scenario())


def test_daemon_call_runs_in_a_daemon_thread() -> None:
    async def scenario() -> None:
        is_daemon = await run_in_daemon(lambda: threading.current_thread().daemon)
        assert is_daemon is True

    asyncio.run(scenario())


def test_daemon_call_does_nothing_bad_when_the_loop_closed() -> None:
    release = threading.Event()
    finished = threading.Event()
    errors: list[threading.ExceptHookArgs] = []
    previous_hook = threading.excepthook

    def work() -> int:
        release.wait(5)
        finished.set()
        return 1

    async def start() -> object:
        return run_in_daemon(work)

    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(start())
    finally:
        loop.close()
    threading.excepthook = errors.append
    try:
        release.set()
        assert finished.wait(5)
        threading.Event().wait(0.05)
    finally:
        threading.excepthook = previous_hook
    assert errors == []


def test_notify_wakeup_sets_an_event_and_ignores_missing_ones() -> None:
    async def scenario() -> None:
        event = asyncio.Event()
        loop = asyncio.get_running_loop()
        notify_wakeup(loop, event)
        await asyncio.sleep(0)
        assert event.is_set() is True
        notify_wakeup(None, event)
        notify_wakeup(loop, None)

    asyncio.run(scenario())
