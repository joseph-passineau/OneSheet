"""Tests for what the poster keeper wants and its normal downloads."""

from __future__ import annotations

import asyncio
from pathlib import Path

from poster_keeper_helpers import (
    FIVE_SECONDS,
    T0,
    ImageServer,
    make_idle,
    make_keeper,
    make_title,
    stop_task,
)
from runner_helpers import FakeClock

from onesheet.poster_keeper import wanted_posters
from onesheet.settings import IdleKind

MAX_POSTERS = 500
THREE_ARRIVALS = 3


def test_wanted_posters_puts_playing_posters_then_idle_titles_in_order() -> None:
    playing = make_title(10, "/main.jpg", ("/other1.jpg", "/other2.jpg"))
    idle = {
        IdleKind.PREVIOUSLY_SHOWN: [make_idle(20, "/idle1.jpg")],
        IdleKind.COMING_SOON: [make_idle(21, "/idle2.jpg")],
    }
    assert wanted_posters(playing, idle) == [
        "/main.jpg",
        "/other1.jpg",
        "/other2.jpg",
        "/idle1.jpg",
        "/idle2.jpg",
    ]
    assert wanted_posters(None, [make_idle(20, "/idle1.jpg")]) == ["/idle1.jpg"]


def test_wanted_posters_stops_at_five_hundred() -> None:
    posters = [make_idle(index, f"/p{index}.jpg") for index in range(600)]
    wanted = wanted_posters(None, posters)
    assert len(wanted) == MAX_POSTERS
    assert wanted[0] == "/p0.jpg"
    assert wanted[-1] == "/p499.jpg"


def test_downloads_missing_posters_one_at_a_time_and_reports_each_arrival(
    tmp_path: Path,
) -> None:
    clock = FakeClock(T0)
    server = ImageServer(clock)
    arrivals: list[str] = []
    arrived = asyncio.Event()

    def on_poster(path: str) -> None:
        arrivals.append(path)
        if len(arrivals) == THREE_ARRIVALS:
            arrived.set()

    playing = [make_title(10, "/m.jpg", ("/o.jpg",))]
    idle = [[make_idle(20, "/i.jpg")]]
    keeper, store, client = make_keeper(
        tmp_path,
        server,
        playing=lambda: playing[0],
        idle=lambda: idle[0],
        on_poster=on_poster,
    )

    async def scenario() -> None:
        task = asyncio.create_task(keeper.run())
        try:
            async with asyncio.timeout(FIVE_SECONDS):
                await arrived.wait()
        finally:
            await stop_task(task)
            client.close()

    asyncio.run(scenario())
    assert arrivals == ["/m.jpg", "/o.jpg", "/i.jpg"]
    assert server.max_active == 1
    assert all(thread.daemon for thread in server.threads)
    assert all(store.has(path) for path in arrivals)


def test_a_change_of_list_downloads_at_once(tmp_path: Path) -> None:
    clock = FakeClock(T0)
    server = ImageServer(clock)
    arrivals: list[str] = []
    first = asyncio.Event()
    second = asyncio.Event()

    def on_poster(path: str) -> None:
        arrivals.append(path)
        if path == "/a.jpg":
            first.set()
        if path == "/b.jpg":
            second.set()

    idle = [[make_idle(20, "/a.jpg")]]
    keeper, _store, client = make_keeper(
        tmp_path,
        server,
        playing=lambda: None,
        idle=lambda: idle[0],
        on_poster=on_poster,
    )

    async def scenario() -> None:
        task = asyncio.create_task(keeper.run())
        try:
            async with asyncio.timeout(FIVE_SECONDS):
                await first.wait()
                idle[0] = [make_idle(21, "/b.jpg")]
                keeper.notify_change()
                await second.wait()
        finally:
            await stop_task(task)
            client.close()

    asyncio.run(scenario())
    assert arrivals == ["/a.jpg", "/b.jpg"]
