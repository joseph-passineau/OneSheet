"""Tests for the live command, with fake players and service pieces."""

from __future__ import annotations

import io
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

import pytest
from engine_helpers import T0
from web_helpers import FakeCatalog

from onesheet import __main__ as live
from onesheet.cast.entries import Entry, Kind
from onesheet.match_command import MISSING_TOKEN_MESSAGE
from onesheet.token_store import TOKEN_ENV
from onesheet.web.server import PORT_IN_USE_MESSAGE

SECRET = "secret-token-value"
STOP_LIMIT_SECONDS = 10.0

_sources: list[FakeSource] = []
_clients: list[FakeClient] = []
_servers: list[FakeServer] = []


class FakeClient:
    def __init__(self) -> None:
        self.closed = False
        _clients.append(self)

    def close(self) -> None:
        self.closed = True


class FakeSource:
    def __init__(self, record: Callable[[Entry], None], addresses: list[str] | None = None) -> None:
        self.record = record
        self.addresses = addresses
        self.entered = False
        self.stopped = False
        self.emitted_on_enter: list[Entry] = []
        _sources.append(self)

    def __enter__(self) -> FakeSource:
        self.entered = True
        for entry in self.emitted_on_enter:
            self.record(entry)
        return self

    def __exit__(self, *_exc_info: object) -> None:
        self.stopped = True


class FakeServer:
    entered = threading.Event()
    release = threading.Event()

    def __init__(self, app: object, host: str, port: int) -> None:
        self.app = app
        self.host = host
        self.port = port
        self.exit_code = 0
        _servers.append(self)


class ReturningServer(FakeServer):
    def run(self) -> None:
        pass


class InterruptServer(FakeServer):
    def run(self) -> None:
        self.entered.set()
        assert self.release.wait(5)
        raise KeyboardInterrupt


def _free_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind((live.LIVE_HOST, 0))
    port = int(sock.getsockname()[1])
    sock.close()
    return port


def _patch_environment(
    monkeypatch: pytest.MonkeyPatch,
    *,
    address: str | None = "192.0.2.10",
    server: type[FakeServer] = ReturningServer,
    source: type[FakeSource] = FakeSource,
    configure: Callable[[Path, str], Path] | None = None,
) -> None:
    monkeypatch.setattr(live, "find_network_address", lambda: address)
    monkeypatch.setattr(live, "PlayerRecorder", source)
    monkeypatch.setattr(live, "create_client", lambda _token: FakeClient())
    monkeypatch.setattr(live, "TmdbCatalog", lambda _client, _lang: FakeCatalog())
    monkeypatch.setattr(live, "create_server", server)
    if configure is not None:
        monkeypatch.setattr(live, "configure_logging", configure)


def test_missing_token_explains_what_to_do() -> None:
    output = io.StringIO()
    code = live.main([], env={}, stdout=output)
    assert code == 1
    assert output.getvalue().strip() == MISSING_TOKEN_MESSAGE


def test_missing_network_returns_one_sentence(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(live, "find_network_address", lambda: None)
    output = io.StringIO()
    code = live.main(
        [],
        env={TOKEN_ENV: SECRET},
        stdout=output,
        home=tmp_path,
    )
    assert code == 1
    assert output.getvalue().strip() == live.NO_NETWORK_MESSAGE


def test_port_in_use_returns_one_sentence_without_a_traceback(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    blocker.bind((live.LIVE_HOST, 0))
    blocker.listen(1)
    port = int(blocker.getsockname()[1])
    try:
        _patch_environment(monkeypatch)
        output = io.StringIO()
        code = live.main(
            ["--port", str(port)],
            env={TOKEN_ENV: SECRET},
            stdout=output,
            home=tmp_path,
        )
    finally:
        blocker.close()
    assert code == 1
    assert output.getvalue().strip() == PORT_IN_USE_MESSAGE.format(port=port)


def test_live_command_follows_players_prints_addresses_and_passes_hosts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_environment(monkeypatch, configure=lambda home, token: home / "log.txt")
    port = _free_port()
    output = io.StringIO()
    code = live.main(
        ["--port", str(port), "--host", "192.0.2.10", "--host", "192.0.2.11"],
        env={TOKEN_ENV: SECRET},
        stdout=output,
        home=tmp_path,
    )
    assert code == 0
    assert (tmp_path / ".onesheet" / "onesheet.db").is_file()
    source = _sources[-1]
    assert source.addresses == ["192.0.2.10", "192.0.2.11"]
    assert source.entered and source.stopped
    assert _clients[-1].closed
    server = _servers[-1]
    assert server.host == live.LIVE_HOST
    assert server.port == port
    lines = output.getvalue().splitlines()
    assert f"Display: http://192.0.2.10:{port}/display" in lines
    assert f"Companion: http://192.0.2.10:{port}/" in lines


def test_live_logs_raw_messages_to_home_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sink: list[FakeSource] = []

    class TalkingSource(FakeSource):
        def __enter__(self) -> FakeSource:
            self.emitted_on_enter.append(
                Entry(
                    time=T0,
                    kind=Kind.MESSAGE,
                    player="00000000-0000-0000-0000-000000000001",
                    data={
                        "namespace": "urn:x-cast:com.google.cast.media",
                        "payload": {"raw": "raw-message-detail"},
                    },
                )
            )
            sink.append(self)
            return super().__enter__()

    _patch_environment(monkeypatch, source=TalkingSource)
    port = _free_port()
    code = live.main(
        ["--port", str(port)],
        env={TOKEN_ENV: SECRET},
        stdout=io.StringIO(),
        home=tmp_path,
    )
    assert code == 0
    assert sink
    log_file = tmp_path / ".onesheet" / "logs" / "onesheet.log"
    text = log_file.read_text(encoding="utf-8")
    assert "raw-message-detail" in text
    assert SECRET not in text


def test_ctrl_c_stops_everything_under_ten_seconds(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    FakeServer.entered.clear()
    FakeServer.release.clear()
    _patch_environment(
        monkeypatch,
        server=InterruptServer,
        configure=lambda home, token: home / "log.txt",
    )
    port = _free_port()
    result: list[int] = []

    def run_live() -> None:
        result.append(
            live.main(
                ["--port", str(port)],
                env={TOKEN_ENV: SECRET},
                stdout=io.StringIO(),
                home=tmp_path,
            )
        )

    thread = threading.Thread(target=run_live)
    thread.start()
    assert FakeServer.entered.wait(5)
    started = time.monotonic()
    FakeServer.release.set()
    thread.join(5)
    elapsed = time.monotonic() - started
    assert elapsed < STOP_LIMIT_SECONDS
    assert result == [0]
    assert _sources[-1].stopped
    assert _clients[-1].closed


def test_live_import_does_not_load_the_simulator() -> None:
    command = [
        sys.executable,
        "-c",
        (
            "import sys, onesheet.__main__; "
            "print(any(name.startswith('onesheet.simulator') for name in sys.modules))"
        ),
    ]
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    assert completed.returncode == 0
    assert completed.stdout.strip() == "False"
