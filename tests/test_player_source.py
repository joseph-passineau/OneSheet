"""Tests for starting and stopping the player recorder from the network address."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable

import pytest

from onesheet.player_source import PlayerSource
from onesheet.web.address import AddressTracker

FIRST_ADDRESS = "192.0.2.10"
SECOND_ADDRESS = "192.0.2.20"
WAIT_SECONDS = 5.0
SHORT_WAIT_SECONDS = 0.05
TWO_INSTANCES = 2
THREE_ATTEMPTS = 3
TWO_WARNINGS = 2
WAIT_SLICE_SECONDS = 0.01


class FakeRecorder:
    instances: list[FakeRecorder] = []

    def __init__(
        self,
        *,
        fail_times: int = 0,
        block_start: bool = False,
        error_type: type[Exception] = OSError,
        exit_error: Exception | None = None,
    ) -> None:
        self.fail_times = fail_times
        self.block_start = block_start
        self.error_type = error_type
        self.exit_error = exit_error
        self.attempts = 0
        self.enter_started = threading.Event()
        self.entered = threading.Event()
        self.release = threading.Event()
        self.stopped = threading.Event()
        self.enter_thread: int | None = None
        self.exit_thread: int | None = None
        FakeRecorder.instances.append(self)

    def __enter__(self) -> FakeRecorder:
        self.enter_thread = threading.get_ident()
        self.enter_started.set()
        self.attempts += 1
        if self.attempts <= self.fail_times:
            raise self.error_type("address not ready")
        if self.block_start:
            self.release.wait(WAIT_SECONDS)
        self.entered.set()
        return self

    def __exit__(self, *_exc_info: object) -> None:
        self.exit_thread = threading.get_ident()
        self.stopped.set()
        if self.exit_error is not None:
            raise self.exit_error


def _tracker(address: list[str | None]) -> AddressTracker:
    tracker = AddressTracker(finder=lambda: address[0])
    tracker.refresh()
    return tracker


def _wait_until(predicate: Callable[[], bool]) -> None:
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(WAIT_SLICE_SECONDS)
    raise AssertionError("condition was not met in time")


def test_no_network_then_a_network_starts_a_recorder_on_another_thread() -> None:
    FakeRecorder.instances.clear()
    address: list[str | None] = [None]
    tracker = _tracker(address)
    source = PlayerSource(tracker, FakeRecorder)
    source.start()
    try:
        time.sleep(SHORT_WAIT_SECONDS)
        assert FakeRecorder.instances == []

        address[0] = FIRST_ADDRESS
        tracker.refresh()
        _wait_until(lambda: len(FakeRecorder.instances) == 1)
        recorder = FakeRecorder.instances[0]
        assert recorder.entered.wait(WAIT_SECONDS)
        assert recorder.enter_thread != threading.get_ident()
    finally:
        source.stop()
    assert recorder.stopped.wait(WAIT_SECONDS)
    assert recorder.exit_thread != threading.get_ident()


def test_a_new_address_stops_the_old_recorder_and_starts_another() -> None:
    FakeRecorder.instances.clear()
    address: list[str | None] = [FIRST_ADDRESS]
    tracker = _tracker(address)
    source = PlayerSource(tracker, FakeRecorder)
    source.start()
    try:
        _wait_until(lambda: len(FakeRecorder.instances) == 1)
        first = FakeRecorder.instances[0]
        assert first.entered.wait(WAIT_SECONDS)

        address[0] = SECOND_ADDRESS
        tracker.refresh()
        assert first.stopped.wait(WAIT_SECONDS)
        _wait_until(lambda: len(FakeRecorder.instances) == TWO_INSTANCES)
        second = FakeRecorder.instances[1]
        assert second.entered.wait(WAIT_SECONDS)

        address[0] = None
        tracker.refresh()
        assert second.stopped.wait(WAIT_SECONDS)
        assert len(FakeRecorder.instances) == TWO_INSTANCES
    finally:
        source.stop()


@pytest.mark.parametrize("error_type", [OSError, RuntimeError])
def test_a_start_failing_twice_is_logged_and_retried_thirty_seconds_later(
    caplog: pytest.LogCaptureFixture,
    error_type: type[Exception],
) -> None:
    FakeRecorder.instances.clear()
    address: list[str | None] = [FIRST_ADDRESS]
    tracker = _tracker(address)
    clock = [1000.0]
    waits: list[float | None] = []

    def wait(event: threading.Event, timeout: float | None) -> bool:
        waits.append(timeout)
        if timeout is None:
            event.wait(WAIT_SECONDS)
            return True
        clock[0] += timeout
        return False

    recorder = FakeRecorder(fail_times=TWO_WARNINGS, error_type=error_type)
    source = PlayerSource(
        tracker,
        lambda: recorder,
        monotonic=lambda: clock[0],
        wait=wait,
    )
    with caplog.at_level(logging.WARNING):
        source.start()
        try:
            assert recorder.entered.wait(WAIT_SECONDS)
        finally:
            source.stop()
    assert recorder.attempts == THREE_ATTEMPTS
    assert waits[:THREE_ATTEMPTS] == [30.0, 30.0, None]
    failures = [
        record
        for record in caplog.records
        if "Could not start listening to players" in record.getMessage()
    ]
    assert len(failures) == TWO_WARNINGS
    assert all(record.exc_info is not None for record in failures)
    assert recorder.stopped.is_set()


def test_a_stop_error_is_logged_with_its_trace_and_the_source_keeps_going(
    caplog: pytest.LogCaptureFixture,
) -> None:
    FakeRecorder.instances.clear()
    address: list[str | None] = [FIRST_ADDRESS]
    tracker = _tracker(address)
    first = FakeRecorder(exit_error=RuntimeError("cannot stop"))
    second = FakeRecorder()
    recorders = iter([first, second])
    source = PlayerSource(tracker, lambda: next(recorders))
    with caplog.at_level(logging.ERROR):
        source.start()
        try:
            assert first.entered.wait(WAIT_SECONDS)
            address[0] = SECOND_ADDRESS
            tracker.refresh()
            assert first.stopped.wait(WAIT_SECONDS)
            _wait_until(lambda: len(FakeRecorder.instances) == TWO_INSTANCES)
            assert second.entered.wait(WAIT_SECONDS)
        finally:
            source.stop()
    failures = [
        record
        for record in caplog.records
        if "Could not stop listening to players cleanly" in record.getMessage()
    ]
    assert len(failures) == 1
    assert failures[0].exc_info is not None
    assert second.stopped.is_set()


def test_a_stop_during_a_start_stops_the_recorder_once_the_start_finishes() -> None:
    FakeRecorder.instances.clear()
    address: list[str | None] = [FIRST_ADDRESS]
    tracker = _tracker(address)
    recorder = FakeRecorder(block_start=True)
    stopped_before_wait: list[bool] = []

    def wait(event: threading.Event, timeout: float | None) -> bool:
        stopped_before_wait.append(recorder.stopped.is_set())
        return event.wait(timeout)

    source = PlayerSource(tracker, lambda: recorder, wait=wait)
    source.start()
    assert recorder.enter_started.wait(WAIT_SECONDS)
    assert recorder.enter_thread is not None
    assert not recorder.entered.is_set()

    stopper = threading.Thread(target=source.stop)
    stopper.start()
    time.sleep(SHORT_WAIT_SECONDS)
    assert stopper.is_alive()
    assert not recorder.stopped.is_set()

    recorder.release.set()
    stopper.join(WAIT_SECONDS)
    assert not stopper.is_alive()
    assert recorder.stopped.wait(WAIT_SECONDS)
    assert stopped_before_wait == [True]
