"""Start, stop and retry the player recorder as the network address changes."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from typing import Protocol

from onesheet.web.address import AddressTracker

RETRY_SECONDS = 30.0
STOP_SECONDS = 10.0

_LOGGER = logging.getLogger(__name__)


class Recorder(Protocol):
    """What PlayerSource needs from a player recorder."""

    def __enter__(self) -> object: ...

    def __exit__(self, *_exc_info: object) -> object: ...


Wait = Callable[[threading.Event, float | None], bool]


def _default_wait(event: threading.Event, timeout: float | None) -> bool:
    return event.wait(timeout)


class PlayerSource:
    """Start a recorder when a network appears, and follow address changes."""

    def __init__(
        self,
        tracker: AddressTracker,
        make_recorder: Callable[[], Recorder],
        retry_seconds: float = RETRY_SECONDS,
        monotonic: Callable[[], float] = time.monotonic,
        wait: Wait = _default_wait,
    ) -> None:
        self._tracker = tracker
        self._make_recorder = make_recorder
        self._retry_seconds = retry_seconds
        self._monotonic = monotonic
        self._wait = wait
        self._wake = threading.Event()
        self._stopping = threading.Event()
        self._thread: threading.Thread | None = None
        tracker.add_listener(self.notify)

    def notify(self) -> None:
        """Ask the source to look at the address again."""
        self._wake.set()

    def start(self) -> None:
        """Start the recorder in a background thread."""
        if self._thread is not None:
            return
        self._thread = threading.Thread(
            target=self._run,
            name="onesheet-player-source",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        """Stop the recorder and wait for the background thread."""
        self._stopping.set()
        self._wake.set()
        thread = self._thread
        if thread is not None:
            thread.join(STOP_SECONDS)

    def _run(self) -> None:
        active_address: str | None = None
        recorder: Recorder | None = None
        retry_at: float | None = None
        try:
            while not self._stopping.is_set():
                self._wake.clear()
                desired = self._tracker.address
                if desired != active_address:
                    if recorder is not None:
                        self._stop_recorder(recorder)
                        recorder = None
                    active_address = desired
                    retry_at = None
                if (
                    desired is not None
                    and recorder is None
                    and (retry_at is None or self._monotonic() >= retry_at)
                ):
                    recorder = self._try_start()
                    retry_at = None if recorder is not None else self._retry_at()
                timeout = self._wait_timeout(desired, recorder, retry_at)
                self._wait(self._wake, timeout)
        finally:
            if recorder is not None:
                self._stop_recorder(recorder)

    def _retry_at(self) -> float:
        return self._monotonic() + self._retry_seconds

    def _wait_timeout(
        self, desired: str | None, recorder: Recorder | None, retry_at: float | None
    ) -> float | None:
        if desired is None or recorder is not None or retry_at is None:
            return None
        return max(0.0, retry_at - self._monotonic())

    def _try_start(self) -> Recorder | None:
        try:
            recorder = self._make_recorder()
            recorder.__enter__()
        except Exception as error:
            _LOGGER.exception("Could not start listening to players: %s", error)
            return None
        if self._stopping.is_set():
            self._stop_recorder(recorder)
            return None
        return recorder

    def _stop_recorder(self, recorder: Recorder) -> None:
        try:
            recorder.__exit__(None, None, None)
        except Exception as error:
            _LOGGER.exception("Could not stop listening to players cleanly: %s", error)
