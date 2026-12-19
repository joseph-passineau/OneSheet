"""Tests that protect the poster keeper's retry, list-change and ordering rules."""

from __future__ import annotations

import asyncio
import contextlib
from pathlib import Path

import pytest
from poster_keeper_helpers import (
    FIVE_SECONDS,
    T0,
    ImageServer,
    StopKeeperError,
    make_idle,
    make_idle_keeper,
    stepping_timeouts,
)
from runner_helpers import FakeClock

from onesheet.poster_keeper import PosterKeeper


def _run_until_stopped(
    monkeypatch: pytest.MonkeyPatch,
    keeper: PosterKeeper,
    timeout_class: type[object],
) -> None:
    monkeypatch.setattr(asyncio, "timeout", timeout_class)

    async def scenario() -> None:
        with pytest.raises(StopKeeperError):
            await asyncio.wait_for(keeper.run(), FIVE_SECONDS)

    asyncio.run(scenario())


def test_a_successful_download_resets_failures_in_a_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = FakeClock(T0)
    server = ImageServer(clock)
    server.fail_names.update({"p0.jpg", "p1.jpg", "p3.jpg", "p4.jpg"})
    arrivals: list[str] = []
    idle = [[make_idle(index, f"/p{index}.jpg") for index in range(6)]]
    keeper, _store, client = make_idle_keeper(tmp_path, server, idle, on_poster=arrivals.append)
    waits: list[float] = []
    stepping_timeouts(monkeypatch, clock, [keeper], waits, limit=1)
    with pytest.raises(StopKeeperError):
        asyncio.run(asyncio.wait_for(keeper.run(), FIVE_SECONDS))
    client.close()

    assert waits == [600.0]
    assert [name for name, _when in server.calls] == [f"p{index}.jpg" for index in range(6)]
    assert arrivals == ["/p2.jpg", "/p5.jpg"]


def test_a_new_list_clears_failed_posters_to_try_them_at_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = FakeClock(T0)
    server = ImageServer(clock)
    server.fail_names.add("p0.jpg")
    idle = [[make_idle(0, "/p0.jpg")]]

    keeper, _store, client = make_idle_keeper(tmp_path, server, idle)
    waits: list[float] = []

    class ChangingTimeout:
        def __init__(self, seconds: float) -> None:
            self.seconds = seconds

        async def __aenter__(self) -> ChangingTimeout:
            waits.append(self.seconds)
            if len(waits) == 1:
                idle[0] = [make_idle(0, "/p0.jpg"), make_idle(1, "/p1.jpg")]
                keeper.notify_change()
                return self
            raise StopKeeperError

        async def __aexit__(self, *_args: object) -> bool:
            return False

    _run_until_stopped(monkeypatch, keeper, ChangingTimeout)
    client.close()
    assert waits == [600.0, 600.0]
    assert [name for name, _when in server.calls] == ["p0.jpg", "p0.jpg", "p1.jpg"]


def test_a_new_list_clears_the_stop_after_three_failures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = FakeClock(T0)
    server = ImageServer(clock)
    server.fail_names.update({"p0.jpg", "p1.jpg", "p2.jpg"})
    arrivals: list[str] = []
    idle = [[make_idle(index, f"/p{index}.jpg") for index in range(3)]]
    keeper, _store, client = make_idle_keeper(tmp_path, server, idle, on_poster=arrivals.append)
    waits: list[float] = []

    class ChangingTimeout:
        def __init__(self, seconds: float) -> None:
            self.seconds = seconds

        async def __aenter__(self) -> ChangingTimeout:
            waits.append(self.seconds)
            if len(waits) == 1:
                idle[0] = [make_idle(3, "/p3.jpg")]
                keeper.notify_change()
                return self
            raise StopKeeperError

        async def __aexit__(self, *_args: object) -> bool:
            return False

    _run_until_stopped(monkeypatch, keeper, ChangingTimeout)
    client.close()
    assert waits == [600.0, 3600.0]
    assert arrivals == ["/p3.jpg"]
    assert [name for name, _when in server.calls] == [
        "p0.jpg",
        "p1.jpg",
        "p2.jpg",
        "p3.jpg",
    ]


def test_a_new_list_interrupts_the_downloads_in_progress(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = FakeClock(T0)
    server = ImageServer(clock)
    server.block = True
    arrivals: list[str] = []
    idle = [[make_idle(0, "/p0.jpg"), make_idle(1, "/p1.jpg")]]
    keeper, _store, client = make_idle_keeper(tmp_path, server, idle, on_poster=arrivals.append)
    waits: list[float] = []
    stepping_timeouts(monkeypatch, clock, [keeper], waits, limit=1)

    async def scenario() -> None:
        task = asyncio.create_task(keeper.run())
        try:
            assert await asyncio.to_thread(server.started.wait, FIVE_SECONDS)
            idle[0] = [make_idle(2, "/p2.jpg")]
            keeper.notify_change()
            await asyncio.sleep(0)
            server.release.set()
            with pytest.raises(StopKeeperError):
                await asyncio.wait_for(task, FIVE_SECONDS)
        finally:
            server.release.set()
            if not task.done():
                task.cancel()
            with contextlib.suppress(asyncio.CancelledError, StopKeeperError):
                await task

    asyncio.run(scenario())
    client.close()

    assert arrivals == ["/p0.jpg", "/p2.jpg"]
    assert [name for name, _when in server.calls] == ["p0.jpg", "p2.jpg"]
