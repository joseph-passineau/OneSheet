"""Tests for finishing an interrupted repair only once."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from updater_archive import NEW, OLD
from updater_helpers import log_text, make_updater, note_rows

import onesheet.update_engine as updater_module
import onesheet.update_rollback as rollback_module
from onesheet.updates import UpdateStatus


class PowerCut(BaseException):
    """Stop the updater while it waits for the new version."""


def test_a_failed_cleanup_after_repair_does_not_restore_the_database_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    updater, _world, links, fixture, _clock, _client = make_updater(tmp_path)
    pending = fixture["home"] / ".onesheet" / "update-pending.json"

    def cut(*_args: object, **_kwargs: object) -> bool:
        raise PowerCut

    monkeypatch.setattr(updater_module.Updater, "_wait_healthy", cut)
    with pytest.raises(PowerCut):
        updater.run()
    assert pending.exists()
    monkeypatch.undo()

    def fail_remove(versions: Path, version: str) -> None:
        raise OSError("the folder is busy")

    monkeypatch.setitem(vars(updater_module), "remove_version", fail_remove)
    monkeypatch.setitem(vars(rollback_module), "remove_version", fail_remove)
    recovered = updater.recover()
    assert recovered is not None and recovered.status is UpdateStatus.UNDONE
    assert not pending.exists()
    assert links.current_target() == fixture["install_root"] / "versions" / OLD
    assert note_rows(fixture["database"]) == ["old data"]
    assert "The new version could not be removed" in log_text(fixture["home"])

    connection = sqlite3.connect(fixture["database"])
    try:
        connection.execute("INSERT INTO note VALUES ('watched after repair')")
        connection.commit()
    finally:
        connection.close()
    monkeypatch.undo()
    assert updater.recover() is None
    assert note_rows(fixture["database"]) == ["old data", "watched after repair"]
    assert (fixture["versions"] / NEW).exists()
