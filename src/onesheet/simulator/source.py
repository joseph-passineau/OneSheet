"""Title sources for the simulator: scenarios and probe recordings."""

from __future__ import annotations

import threading
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import datetime, timedelta

from onesheet.cast.entries import Entry
from onesheet.runner import Clock
from onesheet.simulator.scenarios import SCENARIO_BY_ID

RECORDING_MAX_PAUSE = timedelta(seconds=5)


def retime_recording(entries: Sequence[Entry], start: datetime) -> list[Entry]:
    """Move entries to start and cap every pause at five seconds."""
    if not entries:
        return []
    retimed: list[Entry] = []
    elapsed = timedelta(0)
    previous_time: datetime | None = None
    for entry in entries:
        if previous_time is not None:
            gap = entry.time - previous_time
            gap = max(gap, timedelta(0))
            elapsed += min(gap, RECORDING_MAX_PAUSE)
        retimed.append(replace(entry, time=start + elapsed))
        previous_time = entry.time
    return retimed


class SimulatedSource:
    """A context manager that records entries from a scenario or recording."""

    def __init__(
        self,
        record: Callable[[Entry], None],
        clock: Clock,
        ready: threading.Event | None = None,
    ) -> None:
        self._record = record
        self._clock = clock
        self._ready = ready
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def __enter__(self) -> SimulatedSource:
        return self

    def __exit__(self, *_exc_info: object) -> None:
        self.close()

    def close(self) -> None:
        with self._lock:
            self._stop.set()
            thread = self._thread
            self._thread = None
        if thread is not None:
            thread.join()

    def play_entries(self, entries: Sequence[Entry]) -> None:
        with self._lock:
            self._stop.set()
            previous = self._thread
            stop = threading.Event()
            self._stop = stop
            thread = threading.Thread(
                target=self._run,
                args=(list(entries), stop),
                name="onesheet-simulator",
                daemon=True,
            )
            self._thread = thread
        if previous is not None:
            previous.join()
        thread.start()

    def play_scenario(self, scenario_id: str) -> None:
        scenario = SCENARIO_BY_ID[scenario_id]
        self.play_entries(scenario.build(self._clock()))

    def play_recording(self, entries: Sequence[Entry]) -> None:
        self.play_entries(retime_recording(entries, self._clock()))

    def _run(self, entries: list[Entry], stop: threading.Event) -> None:
        if self._ready is not None:
            self._ready.wait()
        if not entries:
            return
        first = entries[0].time
        for entry in entries:
            delay = (entry.time - first).total_seconds()
            if delay > 0 and stop.wait(delay):
                return
            if stop.is_set():
                return
            self._record(entry)
