"""Tests for the rotating log files and token redaction."""

from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from logging.handlers import RotatingFileHandler
from pathlib import Path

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


def _onesheet_handler() -> RotatingFileHandler:
    root = logging.getLogger()
    for handler in root.handlers:
        if getattr(handler, "_onesheet_log_handler", False):
            assert isinstance(handler, RotatingFileHandler)
            return handler
    raise AssertionError("no log handler configured")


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
