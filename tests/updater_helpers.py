"""Helpers for updater tests: a made-up GitHub, service and archive."""

from __future__ import annotations

import hashlib
import io
import json
import sqlite3
import tarfile
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import httpx
from installer_helpers import bash_path

from onesheet.update_network import DEFAULT_HEALTH_URL
from onesheet.updater import Updater

OLD = "1.0.0"
NEW = "1.1.0"
OLD_KIOSK = b"old kiosk\n"
NEW_KIOSK = b"new kiosk\n"

SETUP_SCRIPT = """#!/usr/bin/env bash
set -euo pipefail
if [ "${1:-}" != "--update" ]; then
  echo "the updater must pass --update" >&2
  exit 9
fi
folder="$(cd "$(dirname "$0")" && pwd)"
version="$(cat "$folder/VERSION")"
dest="$HOME/.local/share/onesheet/versions/$version"
mkdir -p "$dest"
if [ -f "$folder/onesheet-kiosk" ]; then
  cp "$folder/onesheet-kiosk" "$dest/onesheet-kiosk"
fi
printf '%s' "$version" > "$HOME/.setup-called"
: > "$dest/complete"
"""


def make_archive(version: str = NEW, kiosk: bytes = NEW_KIOSK) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for name, data in [
            ("VERSION", f"{version}\n".encode()),
            ("setup.sh", SETUP_SCRIPT.encode()),
            ("onesheet-kiosk", kiosk),
        ]:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o755
            archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


class FakeLinks:
    def __init__(self, install_root: Path, current: str = OLD) -> None:
        self.install_root = install_root
        self.target: Path | None = install_root / "versions" / current
        self.history: list[Path] = []

    def current_target(self) -> Path | None:
        return self.target

    def set_current(self, target: Path) -> None:
        self.target = target
        self.history.append(target)


class FakeWorld:
    def __init__(self, home: Path) -> None:
        self.home = home
        self.running_version: str | None = OLD
        self.playing = False
        self.play_after_setup = False
        self.health_mode = "good"
        self.good_polls = 100
        self.health_calls = 0
        self.service_calls: list[str] = []
        self.browser_restarts = 0
        self.requests: list[str] = []
        self.github_offline = False
        self.release: dict[str, Any] = {}
        self.archive: bytes = b""
        self.archive_stream: Callable[[], httpx.Response] | None = None
        self.on_new_start: Callable[[], None] | None = None
        self.fail_start_new: BaseException | None = None

    def setup_called(self) -> bool:
        return (self.home / ".setup-called").exists()


def _new_version_unhealthy(world: FakeWorld) -> bool:
    if world.health_mode == "never":
        return True
    return world.health_mode == "stops" and world.health_calls > world.good_polls


def _health_response(world: FakeWorld, request: httpx.Request) -> httpx.Response:
    if world.playing or (world.play_after_setup and world.setup_called()):
        return httpx.Response(
            200,
            json={"version": world.running_version, "playing": True, "ready": True},
        )
    if world.running_version is None:
        raise httpx.ConnectError("service stopped", request=request)
    world.health_calls += 1
    if world.running_version == world.release.get("version") and _new_version_unhealthy(world):
        return httpx.Response(503)
    return httpx.Response(
        200,
        json={"version": world.running_version, "playing": False, "ready": True},
    )


def _github_response(world: FakeWorld, request: httpx.Request, url: str) -> httpx.Response:
    if world.github_offline:
        raise httpx.ConnectError("offline", request=request)
    if url.endswith("release.json"):
        return httpx.Response(200, json=world.release)
    if url.endswith(str(world.release.get("name", ""))):
        if world.archive_stream is not None:
            return world.archive_stream()
        return httpx.Response(200, content=world.archive)
    return httpx.Response(404)


def make_handler(world: FakeWorld) -> Callable[[httpx.Request], httpx.Response]:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        world.requests.append(url)
        if "github.com" in url:
            return _github_response(world, request, url)
        if url == DEFAULT_HEALTH_URL:
            return _health_response(world, request)
        return httpx.Response(404)

    return handler


class FakeService:
    def __init__(self, world: FakeWorld, links: FakeLinks) -> None:
        self.world = world
        self.links = links

    def stop(self) -> None:
        self.world.service_calls.append("stop")
        self.world.running_version = None

    def start(self) -> None:
        self.world.service_calls.append("start")
        target = self.links.current_target()
        self.world.running_version = target.name if target is not None else None
        if self.world.running_version == self.world.release.get("version"):
            if self.world.fail_start_new is not None:
                raise self.world.fail_start_new
            if self.world.on_new_start is not None:
                self.world.on_new_start()

    def restart_browser(self) -> None:
        self.world.browser_restarts += 1
        self.world.service_calls.append("restart_browser")


def prepare_home(
    tmp_path: Path,
    *,
    old_kiosk: bytes = OLD_KIOSK,
    archive_kiosk: bytes = NEW_KIOSK,
    archive_version: str = NEW,
) -> dict[str, Any]:
    home = tmp_path / "home"
    home.mkdir()
    install_root = home / ".local" / "share" / "onesheet"
    versions = install_root / "versions"
    for version in (OLD, "0.9.0"):
        folder = versions / version
        folder.mkdir(parents=True)
        (folder / "complete").write_text("done\n", encoding="utf-8")
    (versions / OLD / "onesheet-kiosk").write_bytes(old_kiosk)
    data = home / ".onesheet"
    data.mkdir()
    database = data / "onesheet.db"
    connection = sqlite3.connect(database)
    try:
        connection.execute("CREATE TABLE note (value TEXT)")
        connection.execute("INSERT INTO note VALUES ('old data')")
        connection.commit()
    finally:
        connection.close()
    archive = make_archive(archive_version, archive_kiosk)
    release = {
        "version": archive_version,
        "name": f"onesheet-{archive_version}-arm64.tar.gz",
        "size": len(archive),
        "sha256": hashlib.sha256(archive).hexdigest(),
    }
    return {
        "home": home,
        "install_root": install_root,
        "versions": versions,
        "database": database,
        "archive": archive,
        "release": release,
    }


def read_database_rows(database: Path) -> list[str]:
    connection = sqlite3.connect(database)
    try:
        return [
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        ]
    finally:
        connection.close()


def note_rows(database: Path) -> list[str]:
    connection = sqlite3.connect(database)
    try:
        return [row[0] for row in connection.execute("SELECT value FROM note")]
    finally:
        connection.close()


def make_updater(
    tmp_path: Path,
    *,
    archive_kiosk: bytes = NEW_KIOSK,
    archive_version: str = NEW,
) -> tuple[Updater, FakeWorld, FakeLinks, dict[str, Any], FakeClock, httpx.Client]:
    fixture = prepare_home(
        tmp_path,
        old_kiosk=OLD_KIOSK,
        archive_kiosk=archive_kiosk,
        archive_version=archive_version,
    )
    home = fixture["home"]
    world = FakeWorld(home)
    world.release = fixture["release"]
    world.archive = fixture["archive"]
    links = FakeLinks(fixture["install_root"], OLD)
    service = FakeService(world, links)
    clock = FakeClock()
    client = httpx.Client(transport=httpx.MockTransport(make_handler(world)))
    updater = Updater(
        home=home,
        client=client,
        current_version=OLD,
        service=service,
        links=links,
        release_url="https://github.com/made-up/OneSheet/releases/latest/download/release.json",
        health_timeout=120.0,
        stay_up_seconds=30.0,
        poll_interval=1.0,
        clock=clock,
        sleep=clock.sleep,
        bash=bash_path(),
    )
    return updater, world, links, fixture, clock, client


def result_file(home: Path) -> dict[str, Any]:
    path = home / ".onesheet" / "update-result.json"
    return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))


def log_text(home: Path) -> str:
    return (home / ".onesheet" / "logs" / "update.log").read_text(encoding="utf-8")
