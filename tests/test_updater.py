"""Tests for installing an update with a made-up GitHub and service."""

from __future__ import annotations

import errno
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import httpx
from updater_helpers import (
    NEW,
    OLD,
    OLD_KIOSK,
    make_updater,
    note_rows,
    read_database_rows,
    result_file,
)

from onesheet.updates import UpdateStatus


class FullCardStream(httpx.SyncByteStream):
    def __iter__(self) -> Iterator[bytes]:
        yield b"part"
        raise OSError(errno.ENOSPC, "No space left on device")


def _log_text(home: Path) -> str:
    return (home / ".onesheet" / "logs" / "update.log").read_text(encoding="utf-8")


def test_a_good_update_keeps_the_database_and_deletes_older_versions(tmp_path: Path) -> None:
    updater, world, links, fixture, _clock, _client = make_updater(tmp_path)
    result = updater.run()
    assert result is not None
    assert result.status is UpdateStatus.DONE
    assert result.current_version == OLD
    assert result.next_version == NEW
    assert links.current_target() == fixture["install_root"] / "versions" / NEW
    assert world.service_calls == ["stop", "start", "restart_browser"]
    assert world.running_version == NEW
    assert (fixture["versions"] / NEW / "complete").is_file()
    assert (fixture["versions"] / OLD).is_dir()
    assert not (fixture["versions"] / "0.9.0").exists()
    assert not (fixture["home"] / ".onesheet" / "update-pending.json").exists()
    assert not (fixture["home"] / ".onesheet" / "update").exists()
    assert note_rows(fixture["database"]) == ["old data"]
    assert result_file(fixture["home"]) == {
        "status": "done",
        "current_version": OLD,
        "next_version": NEW,
    }
    assert (fixture["home"] / ".setup-called").read_text(encoding="utf-8") == NEW
    assert "Updated from 1.0.0 to 1.1.0" in _log_text(fixture["home"])
    assert any(url.endswith("/release.json") for url in world.requests)
    assert any(url.endswith("/onesheet-1.1.0-arm64.tar.gz") for url in world.requests)


def test_the_browser_is_not_restarted_when_the_kiosk_script_is_the_same(
    tmp_path: Path,
) -> None:
    updater, world, _links, _fixture, _clock, _client = make_updater(
        tmp_path, archive_kiosk=OLD_KIOSK
    )
    result = updater.run()
    assert result is not None and result.status is UpdateStatus.DONE
    assert world.service_calls == ["stop", "start"]
    assert world.browser_restarts == 0


def test_an_older_release_is_never_offered(tmp_path: Path) -> None:
    updater, world, links, fixture, _clock, _client = make_updater(
        tmp_path, archive_version="0.9.0"
    )
    result = updater.run()
    assert result is not None and result.status is UpdateStatus.NOTHING_NEWER
    assert links.current_target() == fixture["install_root"] / "versions" / OLD
    assert world.service_calls == []
    assert len(world.requests) == 1
    assert result_file(fixture["home"])["status"] == "nothing-newer"


def test_something_playing_stops_before_downloading(tmp_path: Path) -> None:
    updater, world, links, fixture, _clock, _client = make_updater(tmp_path)
    world.playing = True
    result = updater.run()
    assert result is not None and result.status is UpdateStatus.PLAYING
    assert world.service_calls == []
    assert not any("onesheet-" in url for url in world.requests)
    assert links.current_target() == fixture["install_root"] / "versions" / OLD
    assert result_file(fixture["home"])["status"] == "playing"


def test_something_playing_after_install_stops_before_switching(tmp_path: Path) -> None:
    updater, world, links, fixture, _clock, _client = make_updater(tmp_path)
    world.play_after_setup = True
    result = updater.run()
    assert result is not None and result.status is UpdateStatus.PLAYING
    assert world.service_calls == []
    assert links.current_target() == fixture["install_root"] / "versions" / OLD
    assert (fixture["versions"] / NEW / "complete").is_file()
    assert result_file(fixture["home"])["status"] == "playing"


def test_no_internet_is_reported_without_changing_anything(tmp_path: Path) -> None:
    updater, world, links, fixture, _clock, _client = make_updater(tmp_path)
    world.github_offline = True
    result = updater.run()
    assert result is not None and result.status is UpdateStatus.OFFLINE
    assert world.service_calls == []
    assert links.current_target() == fixture["install_root"] / "versions" / OLD
    assert result_file(fixture["home"])["status"] == "offline"
    assert "Could not reach the update server" in _log_text(fixture["home"])


def test_a_damaged_archive_is_refused_before_installing(tmp_path: Path) -> None:
    updater, world, links, fixture, _clock, _client = make_updater(tmp_path)
    world.release["sha256"] = "0" * 64
    result = updater.run()
    assert result is not None and result.status is UpdateStatus.FAILED
    assert world.service_calls == []
    assert links.current_target() == fixture["install_root"] / "versions" / OLD
    assert not (fixture["versions"] / NEW).exists()
    assert not (fixture["home"] / ".setup-called").exists()
    assert "did not match release.json" in _log_text(fixture["home"])


def test_a_full_card_is_reported_and_leaves_the_old_version(tmp_path: Path) -> None:
    updater, world, links, fixture, _clock, _client = make_updater(tmp_path)
    world.archive_stream = lambda: httpx.Response(200, stream=FullCardStream())
    result = updater.run()
    assert result is not None and result.status is UpdateStatus.CARD_FULL
    assert world.service_calls == []
    assert links.current_target() == fixture["install_root"] / "versions" / OLD
    assert not (fixture["versions"] / NEW).exists()
    assert result_file(fixture["home"])["status"] == "card-full"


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
    assert "did not stay up" in _log_text(fixture["home"])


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
