"""Helpers for runner tests: fake clock, engines and catalogs."""

from __future__ import annotations

import asyncio
import contextlib
import threading
from collections.abc import AsyncGenerator, Callable
from datetime import datetime

from engine_helpers import LIGHTHOUSE, T0, make_entry, matched, start_film

from onesheet.cast.entries import Entry, Kind
from onesheet.cast.messages import MEDIA_NAMESPACE, RECEIVER_NAMESPACE
from onesheet.display_content import DisplayContent, DisplayState
from onesheet.engine import Engine, EngineState
from onesheet.feed import Feed
from onesheet.titles import Candidate, Title, TitleKind
from onesheet.tmdb_parsing import CatalogError

STATE_TIMEOUT_SECONDS = 5.0
TOTAL_RECORDINGS = 1000
TWO_LOOKUPS = 2
THREE_LOOKUPS = 3


class FakeClock:
    def __init__(self, now: datetime = T0) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


async def wait_for_state(
    feed: Feed[EngineState],
    predicate: Callable[[EngineState], bool],
) -> EngineState:
    async with asyncio.timeout(STATE_TIMEOUT_SECONDS):
        async for state in feed.listen():
            if predicate(state):
                return state
    raise AssertionError("feed ended before a matching state arrived")


class StaticCatalog:
    def __init__(self, titles: dict[str, Title], candidates: dict[str, Candidate]) -> None:
        self.titles = titles
        self.candidates = candidates

    def search(self, name: str, kind: TitleKind | None) -> list[Candidate]:
        candidate = self.candidates.get(name)
        return [] if candidate is None else [candidate]

    def details(self, kind: TitleKind, tmdb_id: int) -> Title:
        for title in self.titles.values():
            if title.kind is kind and title.tmdb_id == tmdb_id:
                return title
        raise CatalogError("missing fake title")


class RecordingEngine(Engine):
    def __init__(self) -> None:
        super().__init__()
        self.seen: dict[str, list[int]] = {}
        self.total = 0
        self.done: asyncio.Event | None = None

    def handle(self, entry: Entry) -> None:
        value = entry.data.get("value")
        if entry.player is not None and isinstance(value, int) and not isinstance(value, bool):
            self.seen.setdefault(entry.player, []).append(value)
            self.total += 1
            if self.done is not None and self.total >= TOTAL_RECORDINGS:
                self.done.set()
        super().handle(entry)


class TickingEngine(Engine):
    def state(self, now: datetime) -> EngineState:
        content = DisplayContent(
            state=DisplayState.NOTICE,
            marquee=str(int(now.timestamp())),
            poster=None,
            facts=[],
            progress=None,
            message=None,
            notice=None,
        )
        return EngineState(choice=None, content=content, player_name=None, reported_name=None)


class BlockingCatalog:
    def __init__(self, titles: tuple[str, ...]) -> None:
        self.titles = set(titles)
        self.lock = threading.Lock()
        self.active = 0
        self.max_active = 0
        self.calls: list[str] = []
        self.gates: dict[str, threading.Event] = {}
        self.one_started = threading.Event()
        self.two_started = threading.Event()
        self.three_started = threading.Event()
        self.all_done = threading.Event()
        self.finished = threading.Event()

    def search(self, name: str, kind: TitleKind | None) -> list[Candidate]:
        gate = threading.Event()
        with self.lock:
            self.calls.append(name)
            self.gates[name] = gate
            self.active += 1
            self.max_active = max(self.max_active, self.active)
            if len(self.calls) >= 1:
                self.one_started.set()
            if len(self.calls) >= TWO_LOOKUPS:
                self.two_started.set()
            if len(self.calls) >= THREE_LOOKUPS:
                self.three_started.set()
        try:
            gate.wait(STATE_TIMEOUT_SECONDS)
        finally:
            with self.lock:
                self.active -= 1
                if self.active == 0 and len(self.calls) >= 1:
                    self.finished.set()
                if self.active == 0 and len(self.calls) >= THREE_LOOKUPS:
                    self.all_done.set()
        return []

    def release(self, name: str) -> None:
        with self.lock:
            gate = self.gates.get(name)
        if gate is not None:
            gate.set()

    def release_all(self) -> None:
        with self.lock:
            gates = list(self.gates.values())
        for gate in gates:
            gate.set()

    def details(self, kind: TitleKind, tmdb_id: int) -> Title:
        raise CatalogError("missing fake title")

    def released_between(self, first: object, last: object) -> list[Candidate]:
        return []


class ExplodingCatalog:
    def search(self, name: str, kind: TitleKind | None) -> list[Candidate]:
        raise RuntimeError("catalog blew up")

    def details(self, kind: TitleKind, tmdb_id: int) -> Title:
        raise RuntimeError("catalog blew up")

    def released_between(self, first: object, last: object) -> list[Candidate]:
        return []


def player_entries(at: datetime, player: str, title: str) -> list[Entry]:
    media = {
        "contentId": f"content-{title}",
        "duration": 3600.0,
        "metadata": {"title": title, "metadataType": 1, "releaseDate": "2020-01-01"},
    }
    receiver_payload = {
        "type": "RECEIVER_STATUS",
        "status": {
            "applications": [{"appId": f"app-{title}", "displayName": title, "isIdleScreen": False}]
        },
    }
    return [
        make_entry(at, Kind.PLAYER, {"name": title}, player),
        make_entry(
            at,
            Kind.MESSAGE,
            {"namespace": RECEIVER_NAMESPACE, "payload": receiver_payload},
            player,
        ),
        make_entry(
            at,
            Kind.MESSAGE,
            {
                "namespace": MEDIA_NAMESPACE,
                "payload": {
                    "type": "MEDIA_STATUS",
                    "status": [
                        {
                            "playerState": "PLAYING",
                            "mediaSessionId": 1,
                            "currentTime": 0.0,
                            "media": media,
                        }
                    ],
                },
            },
            player,
        ),
    ]


def preloaded_film_engine(engine: Engine, clock: FakeClock) -> None:
    start_film(engine, clock.now)
    requests = engine.match_requests(clock.now)
    assert len(requests) == 1
    engine.match_finished(requests[0], matched(LIGHTHOUSE), clock.now)


async def stop_runner(
    task: asyncio.Task[None], *streams: AsyncGenerator[EngineState, None]
) -> None:
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
    for stream in streams:
        await stream.aclose()
