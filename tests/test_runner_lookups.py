"""Tests for runner lookups running in worker threads."""

from __future__ import annotations

import asyncio
from datetime import timedelta

from engine_helpers import T0, media_entry
from runner_helpers import (
    THREE_LOOKUPS,
    TWO_LOOKUPS,
    BlockingCatalog,
    FakeClock,
    player_entries,
    preloaded_film_engine,
    stop_runner,
    wait_for_state,
)

from onesheet.display_content import DisplayState
from onesheet.engine import Engine
from onesheet.runner import Runner


def _blocked_players() -> tuple[tuple[str, str], ...]:
    return (
        ("00000000-0000-0000-0000-000000000002", "Block A"),
        ("00000000-0000-0000-0000-000000000003", "Block B"),
        ("00000000-0000-0000-0000-000000000004", "Block C"),
    )


def _engine_with_blocked_players(clock: FakeClock) -> tuple[Engine, BlockingCatalog]:
    engine = Engine()
    preloaded_film_engine(engine, clock)
    for player, title in _blocked_players():
        for entry in player_entries(clock.now, player, title):
            engine.handle(entry)
    return engine, BlockingCatalog(("Block A", "Block B", "Block C"))


async def _wait_for_two_blocked_lookups(runner: Runner, catalog: BlockingCatalog) -> None:
    await wait_for_state(
        runner.display, lambda state: state.content.state is DisplayState.NOW_PLAYING
    )
    await asyncio.to_thread(catalog.two_started.wait, 5)
    assert catalog.active == TWO_LOOKUPS
    assert len(catalog.calls) == TWO_LOOKUPS


async def _pause_while_lookups_are_blocked(
    runner: Runner, clock: FakeClock, catalog: BlockingCatalog
) -> None:
    pause_time = clock.now + timedelta(minutes=1)
    clock.now = pause_time
    runner.record(media_entry(pause_time, state="PAUSED", current=60.0))
    paused = await wait_for_state(
        runner.display, lambda state: state.content.state is DisplayState.INTERMISSION
    )
    assert paused.content.marquee == "Intermission"
    assert catalog.active == TWO_LOOKUPS
    assert len(catalog.calls) == TWO_LOOKUPS


async def _release_one_and_check_third_starts(catalog: BlockingCatalog) -> None:
    catalog.release(catalog.calls[0])
    await asyncio.to_thread(catalog.three_started.wait, 5)
    assert len(catalog.calls) == THREE_LOOKUPS
    assert catalog.max_active <= TWO_LOOKUPS
    catalog.release_all()
    await asyncio.to_thread(catalog.all_done.wait, 5)
    assert catalog.max_active <= TWO_LOOKUPS


def test_slow_catalog_decides_nothing_and_pause_still_goes_through() -> None:
    async def scenario() -> None:
        clock = FakeClock()
        engine, catalog = _engine_with_blocked_players(clock)
        runner = Runner(engine, catalog, clock)
        task = asyncio.create_task(runner.run())
        await _wait_for_two_blocked_lookups(runner, catalog)
        await _pause_while_lookups_are_blocked(runner, clock, catalog)
        await _release_one_and_check_third_starts(catalog)
        await stop_runner(task)

    asyncio.run(scenario())


def test_different_players_can_ask_for_the_same_lookup_once() -> None:
    async def scenario() -> None:
        clock = FakeClock()
        engine = Engine()
        catalog = BlockingCatalog(("Same Film",))
        for player in (
            "00000000-0000-0000-0000-000000000002",
            "00000000-0000-0000-0000-000000000003",
        ):
            for entry in player_entries(T0, player, "Same Film"):
                engine.handle(entry)
        runner = Runner(engine, catalog, clock)
        task = asyncio.create_task(runner.run())
        await asyncio.to_thread(catalog.one_started.wait, 5)
        assert catalog.calls == ["Same Film"]
        catalog.release_all()
        await asyncio.to_thread(catalog.finished.wait, 5)
        await stop_runner(task)

    asyncio.run(scenario())
