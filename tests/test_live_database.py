"""Tests for live command errors when the database cannot be opened."""

from __future__ import annotations

import io
import socket
import sqlite3
from pathlib import Path

import pytest

from onesheet import __main__ as live
from onesheet.match_command import TOKEN_ENV

SECRET = "secret-token-value"


def _free_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind((live.LIVE_HOST, 0))
    port = int(sock.getsockname()[1])
    sock.close()
    return port


class _FakeClient:
    def close(self) -> None:
        pass


def _patch_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(live, "find_network_address", lambda: "192.0.2.10")
    monkeypatch.setattr(live, "create_client", lambda _token: _FakeClient())
    monkeypatch.setattr(live, "TmdbCatalog", lambda _client, _lang: None)
    monkeypatch.setattr(live, "configure_logging", lambda home, token: home / "log.txt")


def test_locked_database_prints_one_sentence_without_a_traceback(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_environment(monkeypatch)
    database = tmp_path / ".onesheet" / "onesheet.db"
    database.parent.mkdir(parents=True)
    locker = sqlite3.connect(database, isolation_level=None)
    try:
        locker.execute("CREATE TABLE hold (value INTEGER)")
        locker.execute("BEGIN EXCLUSIVE")
        output = io.StringIO()
        code = live.main(
            ["--port", str(_free_port())],
            env={TOKEN_ENV: SECRET},
            stdout=output,
            home=tmp_path,
        )
    finally:
        locker.close()
    expected = f"Could not open the database at {database} because another program may be using it."
    assert code == 1
    assert output.getvalue().strip() == expected


def test_newer_database_prints_one_sentence_without_a_traceback(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_environment(monkeypatch)
    database = tmp_path / ".onesheet" / "onesheet.db"
    database.parent.mkdir(parents=True)
    connection = sqlite3.connect(database)
    try:
        connection.execute("PRAGMA user_version = 99")
        connection.commit()
    finally:
        connection.close()
    output = io.StringIO()
    code = live.main(
        ["--port", str(_free_port())],
        env={TOKEN_ENV: SECRET},
        stdout=output,
        home=tmp_path,
    )
    assert code == 1
    assert output.getvalue().strip() == "This database was made by a newer version of OneSheet."
