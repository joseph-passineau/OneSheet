"""Tests for the Updates settings page routes and wording."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from web_app_helpers import mark_setup_done
from web_helpers import FakeCatalog, fixed_clock, make_tracker

from onesheet.engine import Engine
from onesheet.update_files import UpdateLock, start_updater_service, write_result
from onesheet.updates import UpdateResult, UpdateStatus
from onesheet.web.app import create_app
from onesheet.web.app_options import WebOptions

HTTP_OK = 200
HTTP_NO_CONTENT = 204
HTTP_NOT_FOUND = 404
HTTP_SERVER_ERROR = 500
MADE_UP_VERSION = "1.0.0"
NEW_VERSION = "1.1.0"
RELEASE_URL = "https://github.test/OneSheet/releases/latest/download/release.json"
RELEASES_API_URL = "https://api.github.test/repos/OneSheet/releases/latest"
COMPANION_CSS = (
    Path(__file__).resolve().parent.parent / "src" / "onesheet" / "web" / "static" / "companion.css"
)
NOTES_STYLE = re.compile(r"\.updates-available-notes\s*\{[^}]*white-space:\s*pre-line")


def _release_json(version: str = NEW_VERSION, archive: bytes = b"archive") -> dict[str, object]:
    return {
        "version": version,
        "name": f"onesheet-{version}-arm64.tar.gz",
        "size": len(archive),
        "sha256": "a" * 64,
    }


def _handler(
    requests: list[str], *, release: dict[str, object], notes: str = "Notes."
) -> Callable[[httpx.Request], httpx.Response]:
    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(str(request.url))
        if str(request.url) == RELEASE_URL:
            if release.get("offline"):
                raise httpx.ConnectError("offline", request=request)
            if release.get("bad"):
                return httpx.Response(500)
            return httpx.Response(200, json=_release_json(str(release["version"])))
        if str(request.url) == RELEASES_API_URL:
            return httpx.Response(200, json={"body": notes, "prerelease": False})
        return httpx.Response(404)

    return handler


@dataclass(frozen=True)
class AppSetup:
    installed: bool = True
    release: dict[str, object] | None = None
    notes: str = "Notes."
    start_update: Callable[[], None] | None = None
    memory: bool = False


def _make_app(
    tmp_path: Path,
    setup: AppSetup | None = None,
    requested: list[str] | None = None,
) -> tuple[FastAPI, list[str], list[bool]]:
    chosen = AppSetup() if setup is None else setup
    requested = [] if requested is None else requested
    started: list[bool] = []
    world: dict[str, object] = {"version": "1.1.0"} if chosen.release is None else chosen.release
    client = httpx.Client(
        transport=httpx.MockTransport(_handler(requested, release=world, notes=chosen.notes))
    )
    tracker, _finder = make_tracker()
    chosen_database = None if chosen.memory else tmp_path / ".onesheet" / "onesheet.db"
    if chosen_database is not None:
        chosen_database.parent.mkdir(parents=True, exist_ok=True)
    app = create_app(
        Engine(),
        FakeCatalog(),
        fixed_clock(),
        options=WebOptions(
            port=8080,
            address_tracker=tracker,
            database_path=chosen_database,
            package_version=MADE_UP_VERSION,
            updates_installed=chosen.installed,
            update_client=client,
            release_url=RELEASE_URL,
            releases_api_url=RELEASES_API_URL,
            start_update=chosen.start_update or (lambda: started.append(True)),
        ),
    )
    mark_setup_done(app)
    return app, requested, started


def _result_path(tmp_path: Path) -> Path:
    return tmp_path / ".onesheet" / "update-result.json"


def test_updates_menu_line_and_page_carry_the_version(tmp_path: Path) -> None:
    app, _requests, _started = _make_app(tmp_path)
    with TestClient(app) as client:
        pages = {page["page"]: page for page in client.get("/api/settings").json()["pages"]}
        html = client.get("/").text
    assert pages["updates"] == {
        "page": "updates",
        "title": "Updates",
        "line": "Version 1.0.0",
    }
    assert 'data-screen="settings-updates"' in html
    assert "OneSheet, version 1.0.0" in html
    assert "Look for a new version" in html


def test_updates_page_outside_an_installation_only_gives_the_version(tmp_path: Path) -> None:
    app, requested, _started = _make_app(tmp_path, AppSetup(installed=False, memory=True))
    with TestClient(app) as client:
        state = client.get("/api/updates").json()
        check = client.post("/api/updates/check")
        install = client.post("/api/updates/install")
    assert state == {
        "version": MADE_UP_VERSION,
        "installed": False,
        "result": None,
        "busy": False,
    }
    assert check.status_code == HTTP_OK
    assert check.json() == {"result": None, "available": None}
    assert install.status_code == HTTP_NOT_FOUND
    assert requested == []


def test_looking_for_a_version_shows_its_number_and_github_notes_as_plain_text(
    tmp_path: Path,
) -> None:
    notes = "The classic marquee is here.\n<script>alert('x')</script>"
    app, requested, _started = _make_app(tmp_path, AppSetup(notes=notes))
    with TestClient(app) as client:
        body = client.post("/api/updates/check").json()
    assert body == {
        "result": None,
        "available": {"version": NEW_VERSION, "notes": notes},
    }
    assert RELEASE_URL in requested
    assert RELEASES_API_URL in requested


def test_release_notes_keep_their_lines_without_markdown_heading_marks(
    tmp_path: Path,
) -> None:
    raw = (
        "### Install from the phone\n\n"
        "- One line on the Raspberry Pi. Fixes #12\n\n"
        "### Watch and pick\n"
        "- The poster follows what plays."
    )
    app, _requested, _started = _make_app(tmp_path, AppSetup(notes=raw))
    with TestClient(app) as client:
        body = client.post("/api/updates/check").json()
    assert body["available"]["notes"] == (
        "Install from the phone\n\n"
        "- One line on the Raspberry Pi. Fixes #12\n\n"
        "Watch and pick\n"
        "- The poster follows what plays."
    )


def test_the_update_notes_style_keeps_line_breaks() -> None:
    css = COMPANION_CSS.read_text(encoding="utf-8")
    assert NOTES_STYLE.search(css)


def test_looking_for_a_version_says_when_there_is_nothing_newer(tmp_path: Path) -> None:
    app, requested, _started = _make_app(tmp_path, AppSetup(release={"version": MADE_UP_VERSION}))
    with TestClient(app) as client:
        body = client.post("/api/updates/check").json()
    assert body == {"result": "You have the latest version.", "available": None}
    assert requested == [RELEASE_URL]


def test_looking_for_a_version_says_when_the_server_is_offline(tmp_path: Path) -> None:
    app, requested, _started = _make_app(tmp_path, AppSetup(release={"offline": True}))
    with TestClient(app) as client:
        body = client.post("/api/updates/check").json()
    assert body == {"result": "The update server can't be reached. Try again.", "available": None}
    assert requested == [RELEASE_URL]


def test_installing_starts_the_updater_service(tmp_path: Path) -> None:
    app, _requested, started = _make_app(tmp_path)
    with TestClient(app) as client:
        response = client.post("/api/updates/install")
    assert response.status_code == HTTP_NO_CONTENT
    assert started == [True]


def test_install_clears_the_old_result_before_starting_the_updater(tmp_path: Path) -> None:
    result_path = _result_path(tmp_path)
    seen: list[bool] = []

    def start() -> None:
        seen.append(result_path.exists())

    app, _requested, _started = _make_app(tmp_path, AppSetup(start_update=start))
    write_result(result_path, UpdateResult(UpdateStatus.DONE, MADE_UP_VERSION, NEW_VERSION))
    with TestClient(app) as client:
        assert client.get("/api/updates").json()["result"] == "Updated to 1.1.0."
        response = client.post("/api/updates/install")
        assert client.get("/api/updates").json()["result"] is None
    assert response.status_code == HTTP_NO_CONTENT
    assert seen == [False]
    assert not result_path.exists()


def test_install_reports_when_the_service_could_not_start(tmp_path: Path) -> None:
    def fail() -> None:
        raise OSError("made-up service failure")

    app, _requested, _started = _make_app(tmp_path, AppSetup(start_update=fail))
    with TestClient(app) as client:
        response = client.post("/api/updates/install")
    assert response.status_code == HTTP_SERVER_ERROR
    assert response.json() == {"detail": "The update could not start. Try again."}


def test_the_default_installer_starts_the_unit_without_blocking(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []

    def run(command: list[str], **_kwargs: Any) -> Any:
        calls.append(command)
        return type("Done", (), {"returncode": 0, "stdout": "", "stderr": ""})()

    monkeypatch.setattr("onesheet.update_files.subprocess.run", run)
    start_updater_service()
    assert calls == [["systemctl", "--user", "start", "--no-block", "onesheet-update.service"]]


@pytest.mark.parametrize(
    ("status", "sentence"),
    [
        (UpdateStatus.DONE, "Updated to 1.1.0."),
        (UpdateStatus.UNDONE, "Version 1.1.0 didn't start, so 1.0.0 is back."),
        (UpdateStatus.PLAYING, "Something is playing. Try again after."),
        (UpdateStatus.OFFLINE, "The update server can't be reached. Try again."),
        (UpdateStatus.CARD_FULL, "Not enough space on the card to update."),
    ],
)
def test_the_updates_page_words_each_saved_result(
    tmp_path: Path, status: UpdateStatus, sentence: str
) -> None:
    app, _requested, _started = _make_app(tmp_path)
    write_result(_result_path(tmp_path), UpdateResult(status, MADE_UP_VERSION, NEW_VERSION))
    with TestClient(app) as client:
        body = client.get("/api/updates").json()
    assert body["result"] == sentence
    assert body["installed"] is True


def test_the_updates_page_reports_when_an_update_is_running(tmp_path: Path) -> None:
    app, _requested, _started = _make_app(tmp_path)
    lock = UpdateLock(tmp_path / ".onesheet" / "update.lock")
    assert lock.acquire()
    try:
        with TestClient(app) as client:
            body = client.get("/api/updates").json()
    finally:
        lock.release()
    assert body == {
        "version": MADE_UP_VERSION,
        "installed": True,
        "result": None,
        "busy": True,
    }
