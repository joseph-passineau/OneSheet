"""Tests for update limits and checks that must not be bypassed."""

from __future__ import annotations

import hashlib
from pathlib import Path

import httpx
import pytest
from updater_archive import NEW, OLD
from updater_helpers import make_updater, note_rows

import onesheet.update_network as network_module
from onesheet.update_network import (
    UpdateStopError,
    download_archive,
    health_ready,
)
from onesheet.updates import ReleaseInfo, UpdateStatus

HEALTH_URL = "http://127.0.0.1/api/health"
RELEASE_URL = "https://github.com/made-up/OneSheet/releases/latest/download/release.json"
MADE_UP_VERSION = "1.0.0"
PROOF_SECONDS = 30.0


def _health_client(body: object) -> httpx.Client:
    return httpx.Client(
        transport=httpx.MockTransport(lambda _request: httpx.Response(200, json=body))
    )


def test_the_health_check_refuses_another_version() -> None:
    with _health_client({"version": "2.0.0", "ready": True}) as client:
        assert health_ready(client, HEALTH_URL, MADE_UP_VERSION) is False


def test_the_health_check_refuses_a_version_that_is_not_ready() -> None:
    with _health_client({"version": MADE_UP_VERSION, "ready": False}) as client:
        assert health_ready(client, HEALTH_URL, MADE_UP_VERSION) is False
    with _health_client({"version": MADE_UP_VERSION}) as client:
        assert health_ready(client, HEALTH_URL, MADE_UP_VERSION) is False


def test_a_good_update_proves_the_new_version_for_thirty_seconds(tmp_path: Path) -> None:
    updater, _world, _links, _fixture, clock, _client = make_updater(tmp_path)
    result = updater.run()
    assert result is not None and result.status is UpdateStatus.DONE
    assert clock.now == PROOF_SECONDS


def test_the_download_stops_when_the_archive_passes_the_size_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = b"x" * 20
    release = ReleaseInfo(
        NEW,
        "onesheet-1.1.0-arm64.tar.gz",
        len(content),
        hashlib.sha256(content).hexdigest(),
    )
    client = httpx.Client(
        transport=httpx.MockTransport(lambda _request: httpx.Response(200, content=content))
    )
    monkeypatch.setattr(network_module, "MAX_ARCHIVE_BYTES", 10)
    with pytest.raises(UpdateStopError) as error:
        download_archive(client, release, RELEASE_URL, tmp_path / "update")
    assert error.value.status is UpdateStatus.FAILED


def test_rollback_removes_the_new_database_wal_and_shm_files(tmp_path: Path) -> None:
    updater, world, links, fixture, _clock, _client = make_updater(tmp_path)
    database = fixture["database"]

    def leave_sidecars() -> None:
        Path(f"{database}-wal").write_bytes(b"new wal")
        Path(f"{database}-shm").write_bytes(b"new shm")

    world.on_new_start = leave_sidecars
    world.health_mode = "stops"
    world.good_polls = 1
    result = updater.run()
    assert result is not None and result.status is UpdateStatus.UNDONE
    assert links.current_target() == fixture["install_root"] / "versions" / OLD
    assert note_rows(database) == ["old data"]
    assert not Path(f"{database}-wal").exists()
    assert not Path(f"{database}-shm").exists()
