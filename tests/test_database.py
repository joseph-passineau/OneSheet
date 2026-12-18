"""Tests for opening, migrating and repairing the database file."""

from __future__ import annotations

import logging
import sqlite3
import threading
from pathlib import Path

import pytest

from onesheet import database
from onesheet.database import DatabaseTooNewError, DatabaseUnavailableError, open_database

EXPECTED_VERSION = 3
OLD_VERSION = 1


def _random_bytes() -> bytes:
    return bytes((index * 37 + 11) % 256 for index in range(4096))


def _damaged_files(folder: Path) -> list[Path]:
    return sorted(folder.glob("onesheet-damaged-*.db"))


def test_open_creates_folder_tables_version_and_pragmas(tmp_path: Path) -> None:
    path = tmp_path / "home" / ".onesheet" / "onesheet.db"
    connection = open_database(path)
    try:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        secure_delete = connection.execute("PRAGMA secure_delete").fetchone()[0]
    finally:
        connection.close()

    assert path.is_file()
    assert version == EXPECTED_VERSION
    assert "settings" in tables
    assert secure_delete == 1


def test_connection_can_be_used_from_another_thread(tmp_path: Path) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    outcome: list[int] = []
    finished = threading.Event()

    def query() -> None:
        outcome.append(connection.execute("SELECT 1").fetchone()[0])
        finished.set()

    thread = threading.Thread(target=query)
    thread.start()
    try:
        assert finished.wait(5)
    finally:
        thread.join(5)
        connection.close()
    assert outcome == [1]


def test_empty_file_is_created_as_a_new_database(tmp_path: Path) -> None:
    path = tmp_path / "onesheet.db"
    path.write_bytes(b"")

    connection = open_database(path)
    try:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
    finally:
        connection.close()

    assert version == EXPECTED_VERSION
    assert _damaged_files(tmp_path) == []


def test_newer_database_is_refused_and_left_as_it_is(tmp_path: Path) -> None:
    path = tmp_path / "onesheet.db"
    connection = open_database(path)
    connection.close()
    raw = sqlite3.connect(path)
    raw.execute("PRAGMA user_version = 99")
    raw.close()
    before = path.read_bytes()

    with pytest.raises(DatabaseTooNewError) as error:
        open_database(path)

    assert str(error.value) == "This database was made by a newer version of OneSheet."
    assert path.read_bytes() == before


def test_random_bytes_are_quarantined_logged_and_replaced(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = tmp_path / "onesheet.db"
    original = _random_bytes()
    path.write_bytes(original)

    with caplog.at_level(logging.ERROR):
        connection = open_database(path)
    try:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
    finally:
        connection.close()

    damaged = _damaged_files(tmp_path)
    assert version == EXPECTED_VERSION
    assert len(damaged) == 1
    assert damaged[0].read_bytes() == original
    assert damaged[0].name.startswith("onesheet-damaged-")
    assert "damaged" in caplog.text


def test_only_the_latest_damaged_file_is_kept(tmp_path: Path) -> None:
    path = tmp_path / "onesheet.db"
    first = _random_bytes()
    second = bytes((index * 53 + 7) % 256 for index in range(4096))

    path.write_bytes(first)
    open_database(path).close()
    path.write_bytes(second)
    open_database(path).close()

    damaged = _damaged_files(tmp_path)
    assert len(damaged) == 1
    assert damaged[0].read_bytes() == second


def test_a_file_cut_in_half_is_quarantined(tmp_path: Path) -> None:
    path = tmp_path / "onesheet.db"
    connection = open_database(path)
    connection.execute("INSERT INTO settings (page, value) VALUES (?, ?)", ("idle", '{"x": 1}'))
    connection.close()
    original = path.read_bytes()
    half = original[: len(original) // 2]
    path.write_bytes(half)

    connection = open_database(path)
    try:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
    finally:
        connection.close()

    damaged = _damaged_files(tmp_path)
    assert version == EXPECTED_VERSION
    assert len(damaged) == 1
    assert damaged[0].read_bytes() == half


def test_a_locked_file_is_not_renamed_and_raises_one_sentence(
    tmp_path: Path,
) -> None:
    path = tmp_path / "onesheet.db"
    open_database(path).close()
    before = path.read_bytes()
    locker = sqlite3.connect(path, timeout=1.0)
    locker.execute("BEGIN EXCLUSIVE")
    try:
        with pytest.raises(DatabaseUnavailableError) as error:
            open_database(path)
    finally:
        locker.execute("ROLLBACK")
        locker.close()

    message = str(error.value)
    assert message.endswith(".")
    assert message.count(". ") == 0
    assert message.startswith("Could not open the database")
    assert path.read_bytes() == before
    assert _damaged_files(tmp_path) == []


def test_a_file_that_cannot_be_opened_is_not_renamed(tmp_path: Path) -> None:
    path = tmp_path / "onesheet.db"
    path.mkdir()

    with pytest.raises(DatabaseUnavailableError) as error:
        open_database(path)

    assert str(error.value).startswith("Could not open the database")
    assert path.is_dir()
    assert _damaged_files(tmp_path) == []


def test_a_version_one_file_gains_the_history_tables(tmp_path: Path) -> None:
    path = tmp_path / "onesheet.db"
    raw = sqlite3.connect(path)
    raw.execute("CREATE TABLE settings (page TEXT PRIMARY KEY, value TEXT NOT NULL)")
    raw.execute("INSERT INTO settings (page, value) VALUES (?, ?)", ("idle", '{"saved": 1}'))
    raw.execute(f"PRAGMA user_version = {OLD_VERSION}")
    raw.commit()
    raw.close()

    connection = open_database(path)
    try:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        saved = connection.execute("SELECT value FROM settings WHERE page = 'idle'").fetchone()[0]
    finally:
        connection.close()

    assert version == EXPECTED_VERSION
    assert {"history", "hidden_titles", "title_cache", "list_cache"} <= tables
    assert saved == '{"saved": 1}'


def test_a_failed_migration_step_is_rolled_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "onesheet.db"

    def broken_step(connection: sqlite3.Connection) -> None:
        connection.execute("CREATE TABLE half_done (id INTEGER)")
        raise RuntimeError("migration stopped")

    monkeypatch.setattr(database, "MIGRATIONS", (broken_step,))
    with pytest.raises(RuntimeError, match="migration stopped"):
        open_database(path)

    raw = sqlite3.connect(path)
    try:
        version = raw.execute("PRAGMA user_version").fetchone()[0]
        half_table = raw.execute(
            "SELECT name FROM sqlite_master WHERE name = 'half_done'"
        ).fetchone()
    finally:
        raw.close()
    assert version == 0
    assert half_table is None
