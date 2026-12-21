"""Tests for the ARM scenario's HTTP helpers on the PC."""

from __future__ import annotations

import importlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, cast

import pytest

ROOT = Path(__file__).resolve().parent.parent
INSTALL_FOLDER = ROOT / "tests" / "install"
SCENARIOS = INSTALL_FOLDER / "arm_scenarios.py"
SETUP_COOKIE = "onesheet_session=made-up-token"
EXPECTED_FOLDER_SNAPSHOTS = 2
DISPLAY_LINE = (
    'data: {"notice": {"lines": [{"text": "Then type this number on your phone:", '
    '"code": "482 915"}]}}'
)


class _Handler(BaseHTTPRequestHandler):
    received: list[object] = []

    def log_message(self, _format: str, *_args: object) -> None:
        return

    def do_GET(self) -> None:
        if self.path == "/events/display":
            self._reply(
                200, b"event: content\n" + DISPLAY_LINE.encode() + b"\n\n", "text/event-stream"
            )
        elif self.path == "/api/settings":
            ok = SETUP_COOKIE in self.headers.get("Cookie", "")
            body = b'{"ok": true}' if ok else b'{"detail": "Enter the PIN.", "reason": "pin"}'
            self._reply(200 if ok else 401, body, "application/json")
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length)) if length else None
        self.received.append((self.path, body))
        if self.path == "/api/pairing/open" and body == {"number": "482915"}:
            self.send_response(204)
            self.send_header("Set-Cookie", f"{SETUP_COOKIE}; Path=/; HttpOnly; SameSite=strict")
            self.end_headers()
        else:
            self._reply(403, b'{"detail": "Wrong number."}', "application/json")

    def _reply(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _client(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.syspath_prepend(str(INSTALL_FOLDER))
    return cast(Any, importlib.import_module("scenario_client"))


def _serve() -> tuple[ThreadingHTTPServer, threading.Thread]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def test_the_suite_asks_the_service_on_port_8080(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _client(monkeypatch)
    assert client.API == "http://127.0.0.1:8080"


def test_the_pairing_number_is_read_from_a_display_event(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _client(monkeypatch)
    assert client.pairing_number_from_display_line(DISPLAY_LINE) == "482915"
    assert client.pairing_number_from_display_line("event: content") is None
    assert client.pairing_number_from_display_line('data: {"notice": null}') is None
    assert client.pairing_number_from_display_line('data: {"notice": {"lines": [{}]}}') is None
    assert client.pairing_number_from_display_line("data: not json") is None


def test_folder_state_keeps_names_and_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = _client(monkeypatch)
    assert client.folder_state(tmp_path / "missing") == {}
    (tmp_path / "one.conf").write_bytes(b"made-up setting\n")
    assert client.folder_state(tmp_path) == {"one.conf": b"made-up setting\n"}


def test_open_pairing_reads_the_display_and_keeps_the_cookie(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _client(monkeypatch)
    _Handler.received = []
    server, thread = _serve()
    try:
        monkeypatch.setattr(client, "API", f"http://127.0.0.1:{server.server_address[1]}")
        client.clear_session()
        number = client.open_pairing(timeout=5.0)
        after = client.api("GET", "/api/settings")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        client.clear_session()
    assert number == "482915"
    assert _Handler.received == [("/api/pairing/open", {"number": "482915"})]
    assert after == (200, {"ok": True})


def test_the_arm_scenario_pairs_from_the_display_and_guards_updates_with_the_pin() -> None:
    text = SCENARIOS.read_text(encoding="utf-8")
    setup = text[text.index("def setup_requests(") :]
    setup = setup[: setup.index("def kill_browser(")]
    assert 'api("GET", "/api/settings")' in setup
    assert setup.index('api("GET", "/api/settings")') < setup.index("open_pairing()")
    assert '"/api/pin"' in setup
    assert "open_pin(" in text
    assert "0o700" in text and "0o755" in text
    assert "HTTP_UNAUTHORIZED" in text
    assert text.count("folder_state(SYSCTL_FOLDER)") >= EXPECTED_FOLDER_SNAPSHOTS
