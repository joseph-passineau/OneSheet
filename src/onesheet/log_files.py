"""Write verbose logs to ten rotating files outside the project."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

ONESHEET_FOLDER = Path(".onesheet")
ONESHEET_FOLDER_MODE = 0o700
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

_LOGGER = logging.getLogger(__name__)


class SecretHider:
    """Hide every secret given to it from log text."""

    def __init__(self, secrets: list[str] | None = None) -> None:
        self._secrets: list[str] = []
        for secret in secrets or []:
            self.add(secret)

    def add(self, secret: str | None) -> None:
        if secret and secret not in self._secrets:
            self._secrets.append(secret)

    def hide(self, text: str) -> str:
        for secret in sorted(self._secrets, key=len, reverse=True):
            text = text.replace(secret, TOKEN_PLACEHOLDER)
        return text


class _RedactingFormatter(logging.Formatter):
    def __init__(self, hider: SecretHider) -> None:
        super().__init__(LOG_FORMAT)
        self.hider = hider

    def format(self, record: logging.LogRecord) -> str:
        return self.hider.hide(super().format(record))


def hide_from_logs(secret: str) -> None:
    """Add a secret to every OneSheet log formatter already configured."""
    for handler in logging.getLogger().handlers:
        if not getattr(handler, HANDLER_MARK, False):
            continue
        formatter = handler.formatter
        if isinstance(formatter, _RedactingFormatter):
            formatter.hider.add(secret)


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


def _restrict_onesheet_folder(folder: Path) -> None:
    try:
        folder.chmod(ONESHEET_FOLDER_MODE)
    except OSError as error:
        _LOGGER.warning("Could not make the OneSheet folder private: %s", error)


def configure_logging(
    home: Path | None = None,
    token: str | None = None,
    file_name: str = LOG_FILE_NAME,
) -> Path:
    """Send verbose logs to rotating files and return the current log path."""
    folder = logs_folder(home)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / file_name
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
    handler.setFormatter(_RedactingFormatter(SecretHider([token] if token else [])))
    handler.addFilter(_LibraryLevelFilter())
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    for name in LIBRARY_LOGGERS:
        logging.getLogger(name).setLevel(logging.INFO)
    _restrict_onesheet_folder(folder.parent)
    return path
