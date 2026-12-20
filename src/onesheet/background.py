"""Run blocking calls in daemon threads and return their outcome to the event loop."""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Callable
from typing import TypeVar, cast

T = TypeVar("T")

_LOGGER = logging.getLogger(__name__)


def _deliver[T](
    result: T | None,
    error: BaseException | None,
    loop: asyncio.AbstractEventLoop,
    future: asyncio.Future[T],
) -> None:
    if loop.is_closed() or future.done():
        return
    if error is not None:
        future.set_exception(error)
    else:
        future.set_result(cast(T, result))


def _schedule[T](
    result: T | None,
    error: BaseException | None,
    loop: asyncio.AbstractEventLoop,
    future: asyncio.Future[T],
) -> None:
    if loop.is_closed():
        return
    try:
        loop.call_soon_threadsafe(_deliver, result, error, loop, future)
    except RuntimeError:
        return


def _work[T](
    function: Callable[[], T],
    loop: asyncio.AbstractEventLoop,
    future: asyncio.Future[T],
) -> None:
    try:
        result = function()
    except Exception as error:
        _LOGGER.debug("A background call failed", exc_info=True)
        _schedule(None, error, loop, future)
    else:
        _schedule(result, None, loop, future)


async def wait_for_wake(event: asyncio.Event, seconds: float) -> None:
    """Wait for a wake-up, or return when the time is up."""
    try:
        async with asyncio.timeout(seconds):
            await event.wait()
    except TimeoutError:
        pass


def notify_wakeup(
    loop: asyncio.AbstractEventLoop | None,
    wake: asyncio.Event | None,
) -> None:
    """Set a waiting event safely, doing nothing when the loop is not ready."""
    if loop is None or wake is None or loop.is_closed():
        return
    try:
        loop.call_soon_threadsafe(wake.set)
    except RuntimeError:
        return


def run_in_daemon[T](function: Callable[[], T]) -> asyncio.Future[T]:
    """Start function in a daemon thread and resolve with its result or error."""
    loop = asyncio.get_running_loop()
    future: asyncio.Future[T] = loop.create_future()
    thread = threading.Thread(
        target=_work, args=(function, loop, future), name="onesheet-background", daemon=True
    )
    thread.start()
    return future
