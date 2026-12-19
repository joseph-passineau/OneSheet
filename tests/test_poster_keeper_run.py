"""Tests for the poster keeper's retries, disk errors, cleanup and stopping."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Iterable
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from poster_keeper_helpers import (
    FIVE_SECONDS,
    T0,
    TWO_SECONDS,
    ImageServer,
    StopKeeperError,
    make_client,
    make_idle,
    make_keeper,
    make_keeper_with_store,
    stepping_timeouts,
)
from runner_helpers import FakeClock

from onesheet.poster_store import PosterStore

TEN_MINUTES = timedelta(minutes=10)
ONE_HOUR = timedelta(hours=1)
TWO_CLEANUPS = 2


def test_after_a_wait_unfailed_posters_go_before_the_failed_ones(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    clock = FakeClock(T0)
    server = ImageServer(clock)
    failed_names = {"p0.jpg", "p1.jpg", "p2.jpg"}
    server.fail_names.update(failed_names)
    arrivals: list[str] = []
    idle = [[make_idle(index, f"/p{index}.jpg") for index in range(6)]]
    keeper, _store, client = make_keeper(
        tmp_path,
        server,
        playing=lambda: None,
        idle=lambda: idle[0],
        on_poster=arrivals.append,
    )
    waits: list[float] = []
    stepping_timeouts(monkeypatch, clock, [keeper], waits, limit=2)

    async def scenario() -> None:
        with pytest.raises(StopKeeperError):
            await asyncio.wait_for(keeper.run(), FIVE_SECONDS)

    with caplog.at_level(logging.WARNING):
        asyncio.run(scenario())
        client.close()
    assert waits == [600.0, 600.0]
    assert [name for name, _when in server.calls] == [
        "p0.jpg",
        "p1.jpg",
        "p2.jpg",
        "p3.jpg",
        "p4.jpg",
        "p5.jpg",
        "p0.jpg",
        "p1.jpg",
        "p2.jpg",
    ]
    assert arrivals == ["/p3.jpg", "/p4.jpg", "/p5.jpg"]


def test_a_failed_poster_is_retried_ten_minutes_later_after_the_others(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    clock = FakeClock(T0)
    server = ImageServer(clock)
    server.fail_once.add("p0.jpg")
    arrivals: list[tuple[str, datetime]] = []
    idle = [[make_idle(1, "/p0.jpg"), make_idle(2, "/p1.jpg")]]
    keeper, _store, client = make_keeper(
        tmp_path,
        server,
        playing=lambda: None,
        idle=lambda: idle[0],
        on_poster=lambda path: arrivals.append((path, clock.now)),
    )
    waits: list[float] = []
    stepping_timeouts(monkeypatch, clock, [keeper], waits, limit=2)

    async def scenario() -> None:
        with pytest.raises(StopKeeperError):
            await asyncio.wait_for(keeper.run(), FIVE_SECONDS)

    with caplog.at_level(logging.WARNING):
        asyncio.run(scenario())
        client.close()
    assert waits == [600.0, 3000.0]
    assert [name for name, _when in server.calls] == ["p0.jpg", "p1.jpg", "p0.jpg"]
    assert arrivals == [("/p1.jpg", T0), ("/p0.jpg", T0 + TEN_MINUTES)]
    assert "p0.jpg" in caplog.text


def test_after_three_failures_in_a_row_it_waits_ten_minutes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    clock = FakeClock(T0)
    server = ImageServer(clock)
    server.fail = True
    idle = [[make_idle(index, f"/p{index}.jpg") for index in range(1, 5)]]
    keeper, _store, client = make_keeper(
        tmp_path, server, playing=lambda: None, idle=lambda: idle[0]
    )
    waits: list[float] = []
    stepping_timeouts(monkeypatch, clock, [keeper], waits, limit=2)

    async def scenario() -> None:
        with pytest.raises(StopKeeperError):
            await asyncio.wait_for(keeper.run(), FIVE_SECONDS)

    with caplog.at_level(logging.WARNING):
        asyncio.run(scenario())
        client.close()
    assert waits == [600.0, 600.0]
    assert [name for name, _when in server.calls] == [
        "p1.jpg",
        "p2.jpg",
        "p3.jpg",
        "p4.jpg",
        "p1.jpg",
        "p2.jpg",
    ]
    assert {when for _name, when in server.calls} == {T0, T0 + TEN_MINUTES}
    assert "Could not download poster" in caplog.text


def test_a_full_or_read_only_disk_is_logged_and_tried_ten_minutes_later(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    clock = FakeClock(T0)
    server = ImageServer(clock)
    store = PosterStore(tmp_path / "posters")
    original_save = store.save
    attempts: list[datetime] = []

    async def flaky_save(path: str, content: bytes) -> None:
        attempts.append(clock.now)
        if len(attempts) == 1:
            raise OSError("No space left on device")
        await original_save(path, content)

    monkeypatch.setattr(store, "save", flaky_save)
    idle = [[make_idle(1, "/p1.jpg")]]
    client = make_client(server)
    keeper = make_keeper_with_store(store, client, clock, lambda: idle[0], lambda path: None)
    waits: list[float] = []
    stepping_timeouts(monkeypatch, clock, [keeper], waits, limit=2)

    async def scenario() -> None:
        with pytest.raises(StopKeeperError):
            await asyncio.wait_for(keeper.run(), FIVE_SECONDS)

    with caplog.at_level(logging.WARNING):
        asyncio.run(scenario())
        client.close()
    assert attempts == [T0, T0 + TEN_MINUTES]
    assert waits == [600.0, 3000.0]
    assert "No space left on device" in caplog.text
    assert store.has("/p1.jpg")


def test_cleanup_runs_at_the_start_and_every_hour(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = FakeClock(T0)
    server = ImageServer(clock)
    store = PosterStore(tmp_path / "posters")
    original_clean = store.keep_only
    cleanup_times: list[datetime] = []

    async def tracking_clean(paths: Iterable[str]) -> None:
        cleanup_times.append(clock.now)
        await original_clean(paths)

    monkeypatch.setattr(store, "keep_only", tracking_clean)
    arrivals: list[str] = []
    idle = [[make_idle(1, "/p1.jpg"), make_idle(2, "/p2.jpg")]]

    def on_poster(path: str) -> None:
        arrivals.append(path)
        if len(arrivals) == TWO_CLEANUPS:
            idle[0] = [make_idle(1, "/p1.jpg")]

    keeper = make_keeper_with_store(
        store,
        make_client(server),
        clock,
        lambda: idle[0],
        on_poster,
    )
    waits: list[float] = []
    stepping_timeouts(monkeypatch, clock, [keeper], waits, limit=2)

    async def scenario() -> None:
        await store.save("/old.jpg", b"old")
        with pytest.raises(StopKeeperError):
            await asyncio.wait_for(keeper.run(), FIVE_SECONDS)

    asyncio.run(scenario())
    assert cleanup_times == [T0, T0 + ONE_HOUR]
    assert waits == [3600.0, 3600.0]
    assert store.has("/p1.jpg")
    assert not store.has("/p2.jpg")
    assert not store.has("/old.jpg")
    assert sorted(entry.name for entry in (tmp_path / "posters").iterdir()) == ["p1.jpg"]


def test_a_cleanup_disk_error_is_logged_and_tried_ten_minutes_later(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    clock = FakeClock(T0)
    server = ImageServer(clock)
    store = PosterStore(tmp_path / "posters")
    original_clean = store.keep_only
    attempts: list[datetime] = []

    async def flaky_clean(paths: Iterable[str]) -> None:
        attempts.append(clock.now)
        if len(attempts) == 1:
            raise OSError("Read-only file system")
        await original_clean(paths)

    monkeypatch.setattr(store, "keep_only", flaky_clean)
    keeper = make_keeper_with_store(store, make_client(server), clock, lambda: [], None)
    waits: list[float] = []
    stepping_timeouts(monkeypatch, clock, [keeper], waits, limit=2)

    async def scenario() -> None:
        with pytest.raises(StopKeeperError):
            await asyncio.wait_for(keeper.run(), FIVE_SECONDS)

    with caplog.at_level(logging.WARNING):
        asyncio.run(scenario())
    assert attempts == [T0, T0 + TEN_MINUTES]
    assert waits == [600.0, 3600.0]
    assert "Read-only file system" in caplog.text


def test_an_image_server_that_never_answers_does_not_block_stopping(
    tmp_path: Path,
) -> None:
    clock = FakeClock(T0)
    server = ImageServer(clock)
    server.block = True
    idle = [[make_idle(1, "/p1.jpg")]]
    keeper, _store, client = make_keeper(
        tmp_path, server, playing=lambda: None, idle=lambda: idle[0]
    )

    async def scenario() -> float:
        task = asyncio.create_task(keeper.run())
        try:
            assert await asyncio.to_thread(server.started.wait, FIVE_SECONDS)
            assert server.calls[0][0] == "p1.jpg"
            assert server.threads[0].daemon is True
            started = asyncio.get_running_loop().time()
            task.cancel()
            async with asyncio.timeout(TWO_SECONDS):
                with pytest.raises(asyncio.CancelledError):
                    await task
            return asyncio.get_running_loop().time() - started
        finally:
            server.release.set()
            if not task.done():
                task.cancel()
            client.close()

    elapsed = asyncio.run(scenario())
    assert elapsed < TWO_SECONDS
