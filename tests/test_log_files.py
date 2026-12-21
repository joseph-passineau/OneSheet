"""Tests for the rotating log files and token redaction."""

from __future__ import annotations

import asyncio
import logging
import os
import stat
from contextlib import suppress
from logging.handlers import RotatingFileHandler
from pathlib import Path

import pytest
from engine_helpers import T0
from runner_helpers import FakeClock, preloaded_film_engine

from onesheet.engine import Engine
from onesheet.log_files import (
    BACKUP_COUNT,
    LOG_FILE_NAME,
    MAX_LOG_BYTES,
    MAX_LOG_FILES,
    configure_logging,
    logs_folder,
)
from onesheet.matching import find_match
from onesheet.playback import ReportedTitle
from onesheet.runner import Runner
from onesheet.simulator.catalog import SimulatorCatalog

SECRET = "secret-token-value"
EXPECTED_LOG_FILES = 10
PRIVATE_MODE = 0o700
OLD_MODE = 0o755


def _onesheet_handler() -> RotatingFileHandler:
    root = logging.getLogger()
    for handler in root.handlers:
        if getattr(handler, "_onesheet_log_handler", False):
            assert isinstance(handler, RotatingFileHandler)
            return handler
    raise AssertionError("no log handler configured")


def _record_chmod(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Path, int]]:
    requested: list[tuple[Path, int]] = []
    original = Path.chmod

    def record(path: Path, mode: int, *, follow_symlinks: bool = True) -> None:
        requested.append((path, mode))
        original(path, mode, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(Path, "chmod", record)
    return requested


def _assert_private(folder: Path) -> None:
    if os.name != "nt":
        assert stat.S_IMODE(folder.stat().st_mode) == PRIVATE_MODE


def test_a_new_onesheet_folder_is_private(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    requested = _record_chmod(monkeypatch)
    configure_logging(tmp_path, SECRET)
    folder = tmp_path / ".onesheet"
    assert (folder, PRIVATE_MODE) in requested
    _assert_private(folder)


def test_an_existing_open_onesheet_folder_is_made_private(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / ".onesheet"
    folder.mkdir()
    folder.chmod(OLD_MODE)
    requested = _record_chmod(monkeypatch)
    configure_logging(tmp_path, SECRET)
    assert (folder, PRIVATE_MODE) in requested
    _assert_private(folder)


def test_failing_to_make_the_folder_private_warns_and_continues(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(_path: Path, _mode: int, *, follow_symlinks: bool = True) -> None:
        del follow_symlinks
        raise PermissionError("made-up permission failure")

    monkeypatch.setattr(Path, "chmod", refuse)
    path = configure_logging(tmp_path, SECRET)
    assert path.is_file()
    assert "Could not make the OneSheet folder private" in path.read_text(encoding="utf-8")


def test_live_logs_go_to_home_folder_not_the_project(tmp_path: Path) -> None:
    path = configure_logging(tmp_path, SECRET)
    assert path == tmp_path / ".onesheet" / "logs" / LOG_FILE_NAME
    assert logs_folder(tmp_path) == tmp_path / ".onesheet" / "logs"
    assert path.is_file()
    assert not path.resolve().is_relative_to(Path.cwd().resolve())


def test_log_file_size_and_file_count_limits(tmp_path: Path) -> None:
    path = configure_logging(tmp_path, SECRET)
    handler = _onesheet_handler()
    assert handler.maxBytes == MAX_LOG_BYTES
    assert MAX_LOG_BYTES == 5 * 1024 * 1024
    assert handler.backupCount == BACKUP_COUNT
    assert handler.backupCount + 1 == MAX_LOG_FILES
    assert MAX_LOG_FILES == EXPECTED_LOG_FILES
    for _ in range(MAX_LOG_FILES + 2):
        handler.doRollover()
    logging.getLogger("onesheet.test").info("kept")
    handler.flush()
    files = list(path.parent.iterdir())
    assert len(files) == MAX_LOG_FILES
    assert all(item.stat().st_size <= MAX_LOG_BYTES for item in files)


def test_token_never_appears_even_with_every_logger_at_debug(tmp_path: Path) -> None:
    path = configure_logging(tmp_path, SECRET)
    logging.getLogger().setLevel(logging.DEBUG)
    for candidate in logging.root.manager.loggerDict.values():
        if isinstance(candidate, logging.Logger):
            candidate.setLevel(logging.DEBUG)
    logging.getLogger("httpcore").debug("send_request_headers authorization=Bearer %s", SECRET)
    logging.getLogger("httpx").info("request header authorization=Bearer %s", SECRET)
    logging.getLogger("onesheet.test").debug("token=%s", SECRET)
    _onesheet_handler().flush()

    text = path.read_text(encoding="utf-8")
    assert SECRET not in text
    assert "send_request_headers" not in text
    assert "authorization=Bearer [hidden]" in text
    assert "token=[hidden]" in text


def test_matches_and_display_changes_are_logged(tmp_path: Path) -> None:
    async def scenario() -> None:
        clock = FakeClock()
        engine = Engine()
        preloaded_film_engine(engine, clock)
        catalog = SimulatorCatalog()
        find_match(ReportedTitle(name="The Last Lighthouse"), None, catalog)
        runner = Runner(engine, catalog, clock)
        task = asyncio.create_task(runner.run())
        stream = runner.display.listen()
        await anext(stream)
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        await stream.aclose()

    path = configure_logging(tmp_path, SECRET)
    asyncio.run(scenario())
    _onesheet_handler().flush()
    text = path.read_text(encoding="utf-8")
    assert "Match for" in text
    assert "Display changed" in text
    assert SECRET not in text
    assert T0.isoformat() in text or "The Last Lighthouse" in text
