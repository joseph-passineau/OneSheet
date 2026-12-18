"""Open the single SQLite database and keep its tables up to date."""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

LOCK_TIMEOUT_SECONDS = 1.0
DAMAGED_PREFIX = "onesheet-damaged-"
DAMAGED_SUFFIX = ".db"
DAMAGED_TIME_FORMAT = "%Y%m%d-%H%M%S-%f"

_LOGGER = logging.getLogger(__name__)


class DatabaseUnavailableError(RuntimeError):
    """The database file is locked or cannot be opened."""


class DatabaseTooNewError(RuntimeError):
    """The database file was written by a newer version of OneSheet."""


Migration = Callable[[sqlite3.Connection], None]


def _create_settings_table(connection: sqlite3.Connection) -> None:
    connection.execute("CREATE TABLE settings (page TEXT PRIMARY KEY, value TEXT NOT NULL)")


def _create_history_tables(connection: sqlite3.Connection) -> None:
    connection.execute(
        "CREATE TABLE history ("
        "id TEXT PRIMARY KEY, "
        "kind TEXT NOT NULL, "
        "tmdb_id INTEGER NOT NULL, "
        "started_at TEXT NOT NULL, "
        "last_shown_at TEXT NOT NULL, "
        "counted_seconds REAL NOT NULL, "
        "source TEXT NOT NULL, "
        "reported_title TEXT, "
        "app_name TEXT, "
        "player_name TEXT, "
        "removed_at TEXT)"
    )
    connection.execute("CREATE INDEX history_title ON history (kind, tmdb_id)")
    connection.execute("CREATE INDEX history_removed ON history (removed_at)")
    connection.execute(
        "CREATE TABLE hidden_titles ("
        "kind TEXT NOT NULL, "
        "tmdb_id INTEGER NOT NULL, "
        "removed_at TEXT NOT NULL, "
        "PRIMARY KEY (kind, tmdb_id))"
    )


def _create_title_cache_tables(connection: sqlite3.Connection) -> None:
    connection.execute(
        "CREATE TABLE title_cache ("
        "kind TEXT NOT NULL, "
        "tmdb_id INTEGER NOT NULL, "
        "language TEXT NOT NULL, "
        "value TEXT NOT NULL, "
        "fetched_at TEXT NOT NULL, "
        "PRIMARY KEY (kind, tmdb_id, language))"
    )
    connection.execute(
        "CREATE TABLE list_cache ("
        "name TEXT PRIMARY KEY, "
        "identifiers TEXT NOT NULL, "
        "fetched_at TEXT NOT NULL)"
    )


MIGRATIONS: tuple[Migration, ...] = (
    _create_settings_table,
    _create_history_tables,
    _create_title_cache_tables,
)


def _open_raw(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(
        path,
        timeout=LOCK_TIMEOUT_SECONDS,
        check_same_thread=False,
        isolation_level=None,
    )


def _quick_check_passed(connection: sqlite3.Connection) -> bool:
    rows = connection.execute("PRAGMA quick_check").fetchall()
    return [[str(value) for value in row] for row in rows] == [["ok"]]


def _unavailable(path: Path) -> DatabaseUnavailableError:
    return DatabaseUnavailableError(
        f"Could not open the database at {path} because another program may be using it."
    )


def _remove_older_damaged(folder: Path, keep: Path) -> None:
    for old in folder.glob(f"{DAMAGED_PREFIX}*{DAMAGED_SUFFIX}"):
        if old == keep:
            continue
        try:
            old.unlink()
        except OSError as error:
            _LOGGER.warning("Could not remove old damaged database %s: %s", old, error)


def _quarantine(path: Path) -> Path:
    stamp = datetime.now(UTC).strftime(DAMAGED_TIME_FORMAT)
    damaged = path.parent / f"{DAMAGED_PREFIX}{stamp}{DAMAGED_SUFFIX}"
    path.replace(damaged)
    _remove_older_damaged(path.parent, damaged)
    return damaged


def _open_new_checked(path: Path) -> sqlite3.Connection:
    try:
        return _open_raw(path)
    except sqlite3.OperationalError as error:
        raise _unavailable(path) from error


def _replace_damaged(path: Path) -> sqlite3.Connection:
    damaged = _quarantine(path)
    _LOGGER.error(
        "The database at %s was damaged and has been replaced. The old file is %s",
        path,
        damaged,
    )
    return _open_new_checked(path)


def _open_checked(path: Path) -> sqlite3.Connection:
    connection: sqlite3.Connection | None = None
    try:
        connection = _open_raw(path)
        healthy = _quick_check_passed(connection)
    except sqlite3.OperationalError as error:
        if connection is not None:
            connection.close()
        raise _unavailable(path) from error
    except sqlite3.DatabaseError:
        if connection is not None:
            connection.close()
        return _replace_damaged(path)
    if healthy:
        return connection
    connection.close()
    return _replace_damaged(path)


def _migrate(connection: sqlite3.Connection, current: int) -> None:
    for version in range(current + 1, len(MIGRATIONS) + 1):
        step = MIGRATIONS[version - 1]
        connection.execute("BEGIN")
        try:
            step(connection)
            connection.execute(f"PRAGMA user_version = {version}")
            connection.execute("COMMIT")
        except BaseException:
            connection.execute("ROLLBACK")
            raise


def open_memory_database() -> sqlite3.Connection:
    """Open a fresh in-memory database with the current tables."""
    connection = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
    connection.execute("PRAGMA secure_delete = ON")
    _migrate(connection, 0)
    return connection


def open_database(path: Path) -> sqlite3.Connection:
    """Open the SQLite file, creating the folder and upgrading its tables."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = _open_checked(path)
    try:
        current = int(connection.execute("PRAGMA user_version").fetchone()[0])
        latest = len(MIGRATIONS)
        if current > latest:
            raise DatabaseTooNewError("This database was made by a newer version of OneSheet.")
        connection.execute("PRAGMA secure_delete = ON")
        if current < latest:
            _migrate(connection, current)
        return connection
    except BaseException:
        connection.close()
        raise
