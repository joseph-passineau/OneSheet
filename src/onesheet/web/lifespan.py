"""Start and stop the web service's background tasks."""

from __future__ import annotations

import asyncio
import logging
import sqlite3
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager
from functools import partial

from fastapi import FastAPI

from onesheet.history import History
from onesheet.idle_updater import IdleUpdater
from onesheet.play_counter import PlayCounter
from onesheet.poster_keeper import PosterKeeper
from onesheet.runner import Clock, Runner
from onesheet.web.address import AddressTracker

HISTORY_PURGE_INTERVAL_SECONDS = 60.0

_LOGGER = logging.getLogger(__name__)


def _report_runner_done(app: FastAPI, task: asyncio.Task[None]) -> None:
    if task.cancelled():
        return
    error = task.exception()
    if error is None:
        return
    app.state.runner_failure = error
    callback: Callable[[BaseException], None] | None = getattr(app.state, "on_runner_failure", None)
    if callback is not None:
        callback(error)


async def _run_updater(updater: IdleUpdater) -> None:
    try:
        await updater.run()
    except asyncio.CancelledError:
        raise
    except Exception:
        _LOGGER.exception("The idle updater failed")
        raise


async def _run_keeper(keeper: PosterKeeper) -> None:
    try:
        await keeper.run()
    except asyncio.CancelledError:
        raise
    except Exception:
        _LOGGER.exception("The poster keeper failed")
        raise


async def _purge_history_loop(history: History, clock: Clock, play_counter: PlayCounter) -> None:
    while True:
        await asyncio.sleep(HISTORY_PURGE_INTERVAL_SECONDS)
        try:
            history.purge(clock(), play_counter.current_title)
        except sqlite3.OperationalError as error:
            _LOGGER.warning("Could not purge the history: %s", error)


async def _run_purge(history: History, clock: Clock, play_counter: PlayCounter) -> None:
    try:
        await _purge_history_loop(history, clock, play_counter)
    except asyncio.CancelledError:
        raise
    except Exception:
        _LOGGER.exception("The history purge failed")
        raise


async def _shutdown(app: FastAPI) -> None:
    runner: Runner = app.state.runner
    runner.close_feeds()
    try:
        play = app.state.play_counter.finish(app.state.clock())
        if play is not None:
            app.state.history.save(play)
            _LOGGER.info("Saved play %r", play)
        app.state.history.purge(app.state.clock(), app.state.play_counter.current_title)
    finally:
        if app.state.owns_image_client:
            app.state.image_client.close()
        app.state.database.close()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    tracker: AddressTracker = app.state.address_tracker
    runner: Runner = app.state.runner
    updater: IdleUpdater = app.state.updater
    keeper: PosterKeeper = app.state.poster_keeper
    history: History = app.state.history
    clock: Clock = app.state.clock
    play_counter: PlayCounter = app.state.play_counter
    tracker.refresh()
    history.purge(clock(), play_counter.current_title)
    tracker_task = asyncio.create_task(tracker.run())
    runner_task = asyncio.create_task(runner.run())
    updater_task = asyncio.create_task(_run_updater(updater))
    keeper_task = asyncio.create_task(_run_keeper(keeper))
    purge_task = asyncio.create_task(_run_purge(history, clock, play_counter))
    for task in (runner_task, updater_task, keeper_task, purge_task):
        task.add_done_callback(partial(_report_runner_done, app))
    try:
        yield
    finally:
        tasks = (runner_task, updater_task, keeper_task, tracker_task, purge_task)
        await _stop_tasks(tasks)
        await _shutdown(app)


async def _stop_tasks(tasks: Sequence[asyncio.Task[None]]) -> None:
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
