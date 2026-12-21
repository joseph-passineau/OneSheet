"""Tests for building and sending the diagnostics report archive."""

from __future__ import annotations

import asyncio
import io
import json
import tempfile
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from engine_helpers import player_entry
from fastapi import FastAPI
from fastapi.testclient import TestClient
from web_helpers import FakeCatalog

from onesheet.database import open_database
from onesheet.diagnostics import UNSAFE_REPORT_MESSAGE, UnsafeReportError
from onesheet.engine import Engine
from onesheet.history import History
from onesheet.pin import hash_pin
from onesheet.play_counter import Play, PlaySource
from onesheet.settings import SettingsStore, SetupSettings
from onesheet.titles import TitleKind
from onesheet.token_store import TOKEN_ENV, TOKEN_FILE_NAME, TokenStore
from onesheet.web import diagnostics_routes
from onesheet.web.app import create_app
from onesheet.web.app_options import WebOptions
from onesheet.web.diagnostics_routes import build_archive, stream_archive

MADE_UP_KEY = "made-up-diagnostics-key"
MADE_UP_PIN = "7391"
START = datetime(2026, 12, 19, 19, 30, tzinfo=UTC)
HTTP_OK = 200
HTTP_UNAUTHORIZED = 401
HTTP_NO_CONTENT = 204
HTTP_INTERNAL = 500
FIFTY_MB = 50 * 1024 * 1024
THIRTY_SECONDS = 30
EXPECTED_POSTER_BYTES = 12


class _Clock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now


def _play() -> Play:
    return Play(
        identifier="play",
        kind=TitleKind.MOVIE,
        tmdb_id=10,
        started_at=START,
        last_shown_at=START,
        counted=timedelta(minutes=20),
        source=PlaySource.CAST,
    )


def _app(
    tmp_path: Path,
    *,
    token: str | None = None,
    pin: bool = False,
) -> tuple[FastAPI, _Clock, Path]:
    folder = tmp_path / ".onesheet"
    logs = folder / "logs"
    logs.mkdir(parents=True)
    connection = open_database(folder / "onesheet.db")
    try:
        store = SettingsStore(connection)
        store.save_setup(SetupSettings(done=True))
        if pin:
            store.save_pin(hash_pin(MADE_UP_PIN))
        History(connection).save(_play())
    finally:
        connection.close()
    token_store = TokenStore(folder, {TOKEN_ENV: token} if token else {})
    (logs / "onesheet.log").write_text("one line\n", encoding="utf-8")
    (logs / "onesheet.log.1").write_text("older line\n", encoding="utf-8")
    clock = _Clock()
    app = create_app(
        Engine(),
        FakeCatalog(),
        clock,
        options=WebOptions(
            port=8080,
            database_path=folder / "onesheet.db",
            token_store=token_store,
        ),
    )
    return app, clock, folder


def _zip_report(response: Any) -> tuple[set[str], dict[str, Any], str]:
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        names = set(archive.namelist())
        text = archive.read("report.json").decode("utf-8")
        return names, json.loads(text), text


def _write_posters(folder: Path) -> None:
    posters = folder / "posters"
    posters.mkdir(exist_ok=True)
    (posters / "a.jpg").write_bytes(b"12345")
    (posters / "b.png").write_bytes(b"1234567")
    (posters / "ignored.tmp").write_bytes(b"ignored")


def test_the_zip_has_logs_and_report_and_no_database_or_token_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model_file = tmp_path / "model"
    model_file.write_bytes(b"Raspberry Pi 5\x00")
    monkeypatch.setattr("onesheet.diagnostics.DEVICE_MODEL_PATH", model_file)
    app, clock, folder = _app(tmp_path, token=MADE_UP_KEY)
    app.state.engine.handle(player_entry(START, "Living room TV"))
    with TestClient(app) as client:
        _write_posters(folder)
        players = client.get("/api/diagnostics/players")
        clock.now = START + timedelta(seconds=THIRTY_SECONDS)
        response = client.get("/api/diagnostics")
    assert players.status_code == HTTP_OK
    assert players.json()[0]["name"] == "Living room TV"
    assert response.status_code == HTTP_OK
    assert response.headers["content-type"].startswith("application/zip")
    assert 'filename="onesheet-2026-12-19.zip"' in response.headers["content-disposition"]
    names, report, report_text = _zip_report(response)
    assert names == {"logs/onesheet.log", "logs/onesheet.log.1", "report.json"}
    assert report["app_version"]
    assert report["python_version"]
    assert report["system"]
    assert report["device_model"] == "Raspberry Pi 5"
    assert report["time_since_start_seconds"] >= THIRTY_SECONDS
    assert report["history_titles"] == 1
    assert report["posters"] == {"count": 2, "bytes": EXPECTED_POSTER_BYTES}
    assert "settings" in report
    assert report["players"][0]["name"] == "Living room TV"
    assert MADE_UP_KEY not in report_text
    assert not any(name.endswith(TOKEN_FILE_NAME) for name in names)
    assert (folder / TOKEN_FILE_NAME).exists() is False


def test_the_temp_archive_is_deleted_after_sending(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    created: list[Path] = []
    original = tempfile.mkstemp

    def recording_mkstemp(
        suffix: str | None = None,
        prefix: str | None = None,
        dir: str | Path | None = None,
        text: bool = False,
    ) -> tuple[int, str]:
        descriptor, name = original(suffix=suffix, prefix=prefix, dir=dir, text=text)
        created.append(Path(name))
        return descriptor, name

    monkeypatch.setattr(tempfile, "mkstemp", recording_mkstemp)
    app, _clock, _folder = _app(tmp_path)
    with TestClient(app) as client:
        response = client.get("/api/diagnostics")
    assert response.status_code == HTTP_OK
    assert created and not created[0].exists()


def test_a_key_in_a_log_stops_the_report_and_names_the_file_without_the_key(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    app, _clock, folder = _app(tmp_path, token=MADE_UP_KEY)
    log_file = folder / "logs" / "onesheet.log"
    log_file.write_text(f"first\n{MADE_UP_KEY}\n", encoding="utf-8")
    with caplog.at_level("ERROR"), TestClient(app) as client:
        response = client.get("/api/diagnostics")
    assert response.status_code == HTTP_INTERNAL
    assert response.json()["detail"] == UNSAFE_REPORT_MESSAGE
    assert MADE_UP_KEY not in response.text
    assert "onesheet.log" in caplog.text
    assert MADE_UP_KEY not in caplog.text


def test_the_pin_hash_and_key_are_not_in_the_archive(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    app, _clock, _folder = _app(tmp_path, token=MADE_UP_KEY, pin=True)
    with TestClient(app) as client:
        assert client.get("/api/diagnostics").status_code == HTTP_UNAUTHORIZED
        opened = client.post("/api/pin/open", json={"pin": MADE_UP_PIN})
        assert opened.status_code == HTTP_NO_CONTENT
        response = client.get("/api/diagnostics")
    assert response.status_code == HTTP_OK
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        for name in archive.namelist():
            content = archive.read(name)
            assert MADE_UP_KEY.encode() not in content
            assert MADE_UP_PIN.encode() not in content
    assert MADE_UP_KEY not in caplog.text
    assert MADE_UP_PIN not in caplog.text


def test_fifty_megabytes_of_logs_still_make_a_small_report(tmp_path: Path) -> None:
    app, _clock, folder = _app(tmp_path)
    log_file = folder / "logs" / "onesheet.log"
    block = b"a line of the log\n" * 4096
    with log_file.open("wb") as file:
        written = 0
        while written < FIFTY_MB:
            file.write(block)
            written += len(block)
    with TestClient(app) as client:
        response = client.get("/api/diagnostics")
    assert response.status_code == HTTP_OK
    assert len(response.content) < FIFTY_MB
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert archive.getinfo("logs/onesheet.log").file_size >= FIFTY_MB


def test_closing_the_stream_deletes_the_temp_file(tmp_path: Path) -> None:
    path = tmp_path / "report.zip"
    path.write_bytes(b"x" * 100)

    async def scenario() -> None:
        generator = stream_archive(path)
        first = await anext(generator)
        assert first
        await generator.aclose()

    asyncio.run(scenario())
    assert not path.exists()


def test_building_an_archive_with_a_secret_leaves_no_file(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created: list[Path] = []
    original = tempfile.mkstemp

    def recording_mkstemp(
        suffix: str | None = None,
        prefix: str | None = None,
        dir: str | Path | None = None,
        text: bool = False,
    ) -> tuple[int, str]:
        descriptor, name = original(suffix=suffix, prefix=prefix, dir=dir, text=text)
        created.append(Path(name))
        return descriptor, name

    monkeypatch.setattr(tempfile, "mkstemp", recording_mkstemp)
    with pytest.raises(UnsafeReportError):
        build_archive({"secret": MADE_UP_KEY}, None, [MADE_UP_KEY])
    assert created and not created[0].exists()
    assert diagnostics_routes.CHUNK_BYTES == 1024 * 1024
