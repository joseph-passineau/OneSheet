"""Shared fake image server and setup helpers for poster keeper tests."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from runner_helpers import FakeClock

from onesheet.idle import IdlePoster
from onesheet.poster_keeper import PosterKeeper, PosterKeeperConfig
from onesheet.poster_store import PosterStore
from onesheet.settings import IdleKind
from onesheet.titles import Title, TitleKind

FIVE_SECONDS = 5.0
TWO_SECONDS = 2.0
OK = 200
UNAVAILABLE = 503
T0 = datetime(2026, 12, 20, 19, 30, tzinfo=UTC)
DAY = date(2026, 12, 20)


class StopKeeperError(Exception):
    pass


class ImageServer:
    def __init__(self, clock: FakeClock) -> None:
        self.clock = clock
        self.calls: list[tuple[str, datetime]] = []
        self.fail = False
        self.fail_names: set[str] = set()
        self.fail_once: set[str] = set()
        self.block = False
        self.started = threading.Event()
        self.release = threading.Event()
        self.lock = threading.Lock()
        self.active = 0
        self.max_active = 0
        self.threads: list[threading.Thread] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        with self.lock:
            self.calls.append((name, self.clock.now))
            self.threads.append(threading.current_thread())
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        try:
            if self.block:
                self.started.set()
                self.release.wait(FIVE_SECONDS)
            if self.fail or name in self.fail_names or name in self.fail_once:
                self.fail_once.discard(name)
                return httpx.Response(UNAVAILABLE)
            return httpx.Response(OK, headers={"content-type": "image/jpeg"}, content=name.encode())
        finally:
            with self.lock:
                self.active -= 1


def make_title(tmdb_id: int, poster: str | None, others: tuple[str, ...] = ()) -> Title:
    return Title(
        kind=TitleKind.MOVIE,
        tmdb_id=tmdb_id,
        name=f"Film {tmdb_id}",
        poster_path=poster,
        other_poster_paths=others,
    )


def make_idle(tmdb_id: int, poster: str) -> IdlePoster:
    return IdlePoster(
        kind=IdleKind.PREVIOUSLY_SHOWN,
        title=make_title(tmdb_id, poster),
        date=DAY,
    )


def make_keeper_with_store(
    store: PosterStore,
    client: httpx.Client,
    clock: FakeClock,
    idle: Callable[[], list[IdlePoster]],
    on_poster: Callable[[str], None] | None = None,
) -> PosterKeeper:
    config = PosterKeeperConfig(
        playing=lambda: None,
        idle=idle,
        on_poster=on_poster,
    )
    return PosterKeeper(store, client, clock, config)


def make_client(server: ImageServer) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(server.handler))


def make_keeper(
    tmp_path: Path,
    server: ImageServer,
    playing: Callable[[], Title | None],
    idle: Callable[[], list[IdlePoster]],
    on_poster: Callable[[str], None] | None = None,
) -> tuple[PosterKeeper, PosterStore, httpx.Client]:
    store = PosterStore(tmp_path / "posters")
    client = make_client(server)
    config = PosterKeeperConfig(
        playing=playing,
        idle=idle,
        on_poster=on_poster,
    )
    return PosterKeeper(store, client, server.clock, config), store, client


def make_idle_keeper(
    tmp_path: Path,
    server: ImageServer,
    idle: list[list[IdlePoster]],
    on_poster: Callable[[str], None] | None = None,
) -> tuple[PosterKeeper, PosterStore, httpx.Client]:
    return make_keeper(
        tmp_path,
        server,
        playing=lambda: None,
        idle=lambda: idle[0],
        on_poster=on_poster,
    )


def stepping_timeouts(
    monkeypatch: pytest.MonkeyPatch,
    clock: FakeClock,
    keeper_box: list[PosterKeeper],
    waits: list[float],
    limit: int,
) -> None:
    class SteppingTimeout:
        def __init__(self, seconds: float) -> None:
            self.seconds = seconds

        async def __aenter__(self) -> SteppingTimeout:
            waits.append(self.seconds)
            if len(waits) >= limit:
                raise StopKeeperError
            clock.now = clock.now + timedelta(seconds=max(self.seconds, 0.0))
            keeper_box[0].notify_change()
            return self

        async def __aexit__(self, *_args: object) -> bool:
            return False

    monkeypatch.setattr(asyncio, "timeout", SteppingTimeout)


async def stop_task(task: asyncio.Task[None]) -> None:
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        async with asyncio.timeout(TWO_SECONDS):
            await task
