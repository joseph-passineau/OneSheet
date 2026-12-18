"""Write verbose logs to ten rotating files outside the project."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

ONESHEET_FOLDER = Path(".onesheet")
LOG_FOLDER = ONESHEET_FOLDER / "logs"
LOG_FILE_NAME = "onesheet.log"
MAX_LOG_BYTES = 5 * 1024 * 1024
MAX_LOG_FILES = 10
BACKUP_COUNT = MAX_LOG_FILES - 1
TOKEN_PLACEHOLDER = "[hidden]"
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"
LIBRARY_LOGGERS = (
    "httpx",
    "httpcore",
    "h11",
    "uvicorn",
    "uvicorn.error",
    "uvicorn.access",
    "asyncio",
    "anyio",
    "pychromecast",
    "zeroconf",
    "socket",
)
HANDLER_MARK = "_onesheet_log_handler"


class _RedactingFormatter(logging.Formatter):
    def __init__(self, token: str | None) -> None:
        super().__init__(LOG_FORMAT)
        self._token = token

    def format(self, record: logging.LogRecord) -> str:
        text = super().format(record)
        if self._token:
            return text.replace(self._token, TOKEN_PLACEHOLDER)
        return text


class _LibraryLevelFilter(logging.Filter):
    """Keep other libraries' debug network details out of the log."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.name == "onesheet" or record.name.startswith("onesheet."):
            return True
        return record.levelno >= logging.INFO


def logs_folder(home: Path | None = None) -> Path:
    """Return the log folder in the user's home, never in the project."""
    root = Path.home() if home is None else home
    return root / LOG_FOLDER


def configure_logging(home: Path | None = None, token: str | None = None) -> Path:
    """Send verbose logs to rotating files and return the current log path."""
    folder = logs_folder(home)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / LOG_FILE_NAME
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, HANDLER_MARK, False):
            root.removeHandler(handler)
            handler.close()
    handler = RotatingFileHandler(
        path,
        maxBytes=MAX_LOG_BYTES,
        backupCount=BACKUP_COUNT,
        encoding="utf-8",
    )
    setattr(handler, HANDLER_MARK, True)
    handler.setFormatter(_RedactingFormatter(token))
    handler.addFilter(_LibraryLevelFilter())
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    for name in LIBRARY_LOGGERS:
        logging.getLogger(name).setLevel(logging.INFO)
    return path
