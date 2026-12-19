"""Tests for stopping the simulator with Ctrl+C."""

from __future__ import annotations

import io
import socket
import threading
import time

import pytest

from onesheet.simulator import command as simulator_command

WAIT_SECONDS = 5.0
STOP_LIMIT_SECONDS = 10.0
SERVER_EXIT_CODE = 7

_sources: list[StubSource] = []


class StubSource:
    def __init__(self, record: object, clock: object, ready: object = None) -> None:
        self.stopped = False
        _sources.append(self)

    def __enter__(self) -> StubSource:
        return self

    def __exit__(self, *_exc_info: object) -> None:
        self.stopped = True


class InterruptServer:
    entered = threading.Event()
    release = threading.Event()

    def __init__(self, _app: object, _host: str, _port: int) -> None:
        self.exit_code = SERVER_EXIT_CODE

    def run(self) -> None:
        self.entered.set()
        assert self.release.wait(WAIT_SECONDS)
        raise KeyboardInterrupt


def _free_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind((simulator_command.DEFAULT_HOST, 0))
    port = int(sock.getsockname()[1])
    sock.close()
    return port


def test_ctrl_c_in_simulator_returns_the_server_exit_code(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    InterruptServer.entered.clear()
    InterruptServer.release.clear()
    monkeypatch.setattr(simulator_command, "SimulatedSource", StubSource)
    monkeypatch.setattr(simulator_command, "create_server", InterruptServer)
    port = _free_port()
    result: list[int] = []

    def run_simulator() -> None:
        result.append(
            simulator_command.main(
                ["--port", str(port)],
                env={},
                stdout=io.StringIO(),
            )
        )

    thread = threading.Thread(target=run_simulator)
    thread.start()
    assert InterruptServer.entered.wait(WAIT_SECONDS)
    started = time.monotonic()
    InterruptServer.release.set()
    thread.join(WAIT_SECONDS)
    elapsed = time.monotonic() - started
    assert elapsed < STOP_LIMIT_SECONDS
    assert result == [SERVER_EXIT_CODE]
    assert _sources[-1].stopped
