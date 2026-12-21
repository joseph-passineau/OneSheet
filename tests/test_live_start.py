"""Tests for starting live without a key or without a network."""

from __future__ import annotations

import io
import logging
import socket
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from onesheet import __main__ as live
from onesheet.engine import Engine
from onesheet.live_catalog import LiveCatalog
from onesheet.token_store import TOKEN_ENV, TokenStore
from onesheet.web.app import create_app
from onesheet.web.app_options import WebOptions

WAIT_SECONDS = 2.2
MADE_UP_TOKEN = "made-up-good-token"
HTTP_OK = 200
MAX_WARNINGS = 1


def _free_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind((live.LIVE_HOST, 0))
    port = int(sock.getsockname()[1])
    sock.close()
    return port


class ReturningServer:
    exit_code = 0

    def __init__(self, app: FastAPI, host: str, port: int) -> None:
        self.app = app
        self.host = host
        self.port = port

    def run(self) -> None:
        pass


def test_without_a_key_the_service_starts_and_sends_no_request(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def must_not_create_client(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("no client should be created without a key")

    monkeypatch.setattr("onesheet.live_catalog.create_client", must_not_create_client)
    monkeypatch.setattr(live, "find_network_address", lambda: None)
    monkeypatch.setattr(live, "create_server", ReturningServer)
    monkeypatch.setattr(live, "configure_logging", lambda home, token: home / "log.txt")
    output = io.StringIO()
    code = live.main(["--port", str(_free_port())], env={}, stdout=output, home=tmp_path)
    assert code == 0


def test_without_a_network_the_service_starts_and_waits(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(live, "find_network_address", lambda: None)
    monkeypatch.setattr(live, "create_server", ReturningServer)
    monkeypatch.setattr(live, "configure_logging", lambda home, token: home / "log.txt")
    output = io.StringIO()
    code = live.main(["--port", str(_free_port())], env={}, stdout=output, home=tmp_path)
    assert code == 0
    assert "No home network" not in output.getvalue()


def test_the_command_prints_addresses_when_known_and_again_when_they_change(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    current = ["192.0.2.10"]
    monkeypatch.setattr(live, "find_network_address", lambda: current[0])
    monkeypatch.setattr(live, "configure_logging", lambda home, token: home / "log.txt")

    class ChangingServer(ReturningServer):
        def run(self) -> None:
            current[0] = "192.0.2.20"
            self.app.state.address_tracker.refresh()

    monkeypatch.setattr(live, "create_server", ChangingServer)
    port = _free_port()
    output = io.StringIO()
    code = live.main(["--port", str(port)], env={}, stdout=output, home=tmp_path)
    assert code == 0
    lines = output.getvalue().splitlines()
    assert f"Display: http://192.0.2.10:{port}/display" in lines
    assert f"Companion: http://192.0.2.10:{port}/" in lines
    assert f"Display: http://192.0.2.20:{port}/display" in lines
    assert f"Companion: http://192.0.2.20:{port}/" in lines


def test_without_a_key_no_warning_is_repeated_every_second(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def must_not_create_client(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("no client should be created without a key")

    monkeypatch.setattr("onesheet.live_catalog.create_client", must_not_create_client)
    store = TokenStore(tmp_path / ".onesheet", {})
    catalog = LiveCatalog()

    def fixed_clock() -> datetime:
        return datetime(2026, 12, 19, tzinfo=UTC)

    app = create_app(
        Engine(),
        catalog,
        fixed_clock,
        options=WebOptions(token_store=store, database_path=tmp_path / "onesheet.db"),
    )
    with caplog.at_level(logging.WARNING), TestClient(app) as client:
        assert client.get("/").status_code == HTTP_OK
        time.sleep(WAIT_SECONDS)
    assert caplog.text.count("No TMDB key yet") <= MAX_WARNINGS


def test_port_in_use_still_returns_one_sentence(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    blocker.bind((live.LIVE_HOST, 0))
    blocker.listen(1)
    port = int(blocker.getsockname()[1])
    try:
        monkeypatch.setattr(live, "find_network_address", lambda: "192.0.2.10")
        output = io.StringIO()
        code = live.main(
            ["--port", str(port)],
            env={TOKEN_ENV: MADE_UP_TOKEN},
            stdout=output,
            home=tmp_path,
        )
    finally:
        blocker.close()
    expected = f"Port {port} is already in use. Choose another port with --port."
    assert code == 1
    assert output.getvalue().strip() == expected
