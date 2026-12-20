"""Tests for putting an old OneSheet version back after a failed update."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from updater_archive import NEW, OLD
from updater_helpers import (
    log_text,
    make_updater,
    note_rows,
    read_database_rows,
    result_file,
)

import onesheet.update_rollback as rollback_module
from onesheet.update_files import remove_version
from onesheet.updates import UpdateStatus


def test_a_new_version_that_never_answers_is_rolled_back(tmp_path: Path) -> None:
    updater, world, links, fixture, _clock, _client = make_updater(tmp_path)
    world.health_mode = "never"
    result = updater.run()
    assert result is not None and result.status is UpdateStatus.UNDONE
    assert result.current_version == OLD
    assert result.next_version == NEW
    assert links.current_target() == fixture["install_root"] / "versions" / OLD
    assert world.running_version == OLD
    assert world.service_calls == ["stop", "start", "stop", "start"]
    assert not (fixture["versions"] / NEW).exists()
    assert note_rows(fixture["database"]) == ["old data"]
    assert not (fixture["home"] / ".onesheet" / "update-pending.json").exists()
    assert result_file(fixture["home"])["status"] == "undone"


def test_a_new_version_that_answers_then_stops_is_rolled_back(tmp_path: Path) -> None:
    updater, world, links, fixture, _clock, _client = make_updater(tmp_path)
    world.health_mode = "stops"
    world.good_polls = 2
    result = updater.run()
    assert result is not None and result.status is UpdateStatus.UNDONE
    assert links.current_target() == fixture["install_root"] / "versions" / OLD
    assert world.running_version == OLD
    assert note_rows(fixture["database"]) == ["old data"]
    assert "did not stay up" in log_text(fixture["home"])


def test_rollback_restores_the_database_after_the_new_version_changed_it(
    tmp_path: Path,
) -> None:
    updater, world, links, fixture, _clock, _client = make_updater(tmp_path)
    database = fixture["database"]

    def change_database() -> None:
        connection = sqlite3.connect(database)
        try:
            connection.execute("CREATE TABLE added (value TEXT)")
            connection.execute("INSERT INTO note VALUES ('new data')")
            connection.commit()
        finally:
            connection.close()

    world.on_new_start = change_database
    world.health_mode = "stops"
    world.good_polls = 1
    result = updater.run()
    assert result is not None and result.status is UpdateStatus.UNDONE
    assert read_database_rows(database) == ["note"]
    assert note_rows(database) == ["old data"]
    assert links.current_target() == fixture["install_root"] / "versions" / OLD


def test_rollback_starts_the_old_version_before_deleting_the_new_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    updater, world, _links, fixture, _clock, _client = make_updater(tmp_path)
    world.health_mode = "never"
    seen: list[str | None] = []

    def watch(versions: Path, version: str) -> None:
        seen.append(world.running_version)
        remove_version(versions, version)

    monkeypatch.setitem(vars(rollback_module), "remove_version", watch)
    result = updater.run()
    assert result is not None and result.status is UpdateStatus.UNDONE
    assert seen == [OLD]
    assert world.running_version == OLD
    assert not (fixture["versions"] / NEW).exists()


def test_a_failed_new_version_deletion_is_only_a_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    updater, world, links, fixture, _clock, _client = make_updater(tmp_path)
    world.health_mode = "never"

    def fail_remove(versions: Path, version: str) -> None:
        raise OSError("the folder is busy")

    monkeypatch.setitem(vars(rollback_module), "remove_version", fail_remove)
    result = updater.run()
    assert result is not None and result.status is UpdateStatus.UNDONE
    assert world.running_version == OLD
    assert world.service_calls[-1] == "start"
    assert links.current_target() == fixture["install_root"] / "versions" / OLD
    assert "The new version could not be removed" in log_text(fixture["home"])
    assert not (fixture["home"] / ".onesheet" / "update-pending.json").exists()
    assert not (fixture["home"] / ".onesheet" / "update").exists()


def test_rollback_starts_the_old_version_and_keeps_a_missing_database_restore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    updater, world, links, fixture, _clock, _client = make_updater(tmp_path)
    world.health_mode = "never"

    def fail_restore(backup: Path, database: Path) -> None:
        raise OSError("could not restore the database")

    monkeypatch.setattr(rollback_module, "restore_database", fail_restore)
    result = updater.run()
    assert result is not None and result.status is UpdateStatus.FAILED
    assert world.running_version == OLD
    assert world.service_calls[-1] == "start"
    assert links.current_target() == fixture["install_root"] / "versions" / OLD
    assert (fixture["home"] / ".onesheet" / "update-pending.json").exists()
    assert (fixture["home"] / ".onesheet" / "update" / "onesheet.db.backup").exists()
