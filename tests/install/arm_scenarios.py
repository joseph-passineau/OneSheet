"""The runs inside the Raspberry Pi OS container for the ARM install tests."""

from __future__ import annotations

import json
import os
import signal
import sqlite3
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from scenario_client import (
    HEALTH_TIMEOUT,
    HTTP_NO_CONTENT,
    HTTP_OK,
    api,
    run,
    say,
    wait_health,
    wait_poster,
    wait_quiet,
)

TEST_ROOT = Path("/opt/onesheet-test")
INFO = json.loads((TEST_ROOT / "info.json").read_text(encoding="utf-8"))
STATE = TEST_ROOT / "state.json"
LATEST = TEST_ROOT / "latest"
HOME = Path("/home/pi")
PREFIX = "/home/pi/.local/share/onesheet"
UPDATE_TIMEOUT = 360.0
BROWSER_TIMEOUT = 15.0
POSTER_ID = 11


def capture(name: str) -> None:
    target = TEST_ROOT / "pictures" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    result = run(["grim", str(target)], timeout=30.0)
    if result.returncode != 0 or not target.is_file():
        raise AssertionError(f"picture {name} could not be taken: {result.stderr.strip()}")
    say(f"picture: {name}")


def chromium_entries() -> dict[int, str]:
    found: dict[int, str] = {}
    for child in Path("/proc").iterdir():
        if not child.name.isdigit():
            continue
        try:
            cmdline = (
                (child / "cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace")
            )
        except OSError:
            continue
        if "chromium" in cmdline and "--kiosk" in cmdline:
            found[int(child.name)] = cmdline
    return found


def wait_browser(*, timeout: float = 60.0) -> set[int]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        entries = chromium_entries()
        if entries:
            return set(entries)
        time.sleep(1.0)
    raise AssertionError("the kiosk browser did not start")


def seed_history() -> None:
    database = HOME / ".onesheet" / "onesheet.db"
    now = datetime.now(UTC).isoformat()
    connection = sqlite3.connect(database, timeout=10.0)
    try:
        connection.execute(
            "INSERT OR REPLACE INTO history "
            "(id, kind, tmdb_id, started_at, last_shown_at, counted_seconds, "
            "source, reported_title, app_name, player_name, removed_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)",
            (
                "made-up-history",
                "movie",
                POSTER_ID,
                now,
                now,
                700.0,
                "cast",
                "Paper Foxes",
                "made-up app",
                "Living room TV",
            ),
        )
        connection.commit()
    finally:
        connection.close()


def history_count() -> int:
    connection = sqlite3.connect(HOME / ".onesheet" / "onesheet.db", timeout=10.0)
    try:
        row = connection.execute(
            "SELECT COUNT(*) FROM history WHERE id = ?", ("made-up-history",)
        ).fetchone()
        return int(row[0]) if row else 0
    finally:
        connection.close()


def settings_snapshot() -> dict[str, Any]:
    status, body = api("GET", "/api/settings")
    assert status == HTTP_OK and isinstance(body, dict), body
    return dict(body["values"])


def wait_result(expected: str, *, timeout: float = UPDATE_TIMEOUT) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            status, body = api("GET", "/api/updates", timeout=3.0)
        except OSError:
            time.sleep(1.0)
            continue
        if status == HTTP_OK and isinstance(body, dict) and body.get("result") == expected:
            return body
        time.sleep(1.0)
    raise AssertionError(f"update result did not become {expected!r}")


def phase_install() -> None:
    autostart = HOME / ".config" / "labwc" / "autostart"
    STATE.write_text(
        json.dumps(
            {"autostart": autostart.read_text(encoding="utf-8") if autostart.exists() else None}
        ),
        encoding="utf-8",
    )
    version = INFO["current"]
    package = TEST_ROOT / "repos" / "current" / "site" / "install.sh"
    result = run(["bash", str(package), "--version", version], timeout=900.0)
    assert result.returncode == 0, result.stderr + result.stdout
    assert "OneSheet is ready. Restart the Raspberry Pi to start the show." in result.stdout
    say("first install: ok")


def setup_requests() -> None:
    calls: list[tuple[str, str, dict[str, Any] | None]] = [
        ("PUT", "/api/settings/screen", {"rotation": "right"}),
        ("PUT", "/api/key", {"key": "made-up-test-tmdb-key"}),
        ("PUT", "/api/settings/language", {"posters": "en-CA"}),
        (
            "PUT",
            "/api/settings/idle",
            {"kinds": ["coming-soon"], "rating_limit": "PG", "time_per_poster_seconds": 60},
        ),
        ("PUT", "/api/settings/players", {"followed": []}),
        ("POST", "/api/setup/done", None),
        ("POST", "/api/pick", {"kind": "movie", "tmdb_id": POSTER_ID}),
    ]
    for method, path, body in calls:
        status, answer = api(method, path, body)
        assert status == HTTP_NO_CONTENT, (method, path, status, answer)
    wait_poster("/posters/poster.png", HOME / ".onesheet" / "logs" / "onesheet.log")
    wait_quiet()
    capture("02-poster-turned.png")


def kill_browser() -> None:
    old = chromium_entries()
    assert old, "no kiosk browser process to stop"
    signal_any: Any = signal
    os.kill(next(iter(old)), signal_any.SIGKILL)
    deadline = time.monotonic() + BROWSER_TIMEOUT
    while time.monotonic() < deadline:
        if set(chromium_entries()) - set(old):
            return
        time.sleep(0.5)
    raise AssertionError("the browser did not come back within 15 seconds")


def phase_after_boot() -> None:
    wait_health(INFO["current"], timeout=HEALTH_TIMEOUT)
    wait_browser()
    wait_quiet()
    capture("01-setup.png")
    setup_requests()
    seed_history()
    STATE.write_text(
        json.dumps(
            {
                **json.loads(STATE.read_text(encoding="utf-8")),
                "settings": settings_snapshot(),
            }
        ),
        encoding="utf-8",
    )
    kill_browser()
    say("setup and browser restart: ok")


def assert_preserved() -> None:
    state = json.loads(STATE.read_text(encoding="utf-8"))
    assert settings_snapshot() == state["settings"]
    assert history_count() == 1


def wait_new_log_line(marker: str, offset: int, *, timeout: float = 60.0) -> None:
    log_file = HOME / ".onesheet" / "logs" / "onesheet.log"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if log_file.exists():
            with log_file.open("rb") as file:
                file.seek(offset)
                text = file.read().decode("utf-8", "replace")
            if marker in text:
                return
        time.sleep(0.5)
    raise AssertionError(f"the page did not reload for {marker!r}")


def update_to(
    version: str,
    expected_result: str,
    running_version: str,
    *,
    check_reload: bool = False,
) -> None:
    log_file = HOME / ".onesheet" / "logs" / "onesheet.log"
    log_offset = log_file.stat().st_size if log_file.exists() else 0
    LATEST.write_text(version, encoding="utf-8")
    status, check = api("POST", "/api/updates/check", timeout=60.0)
    assert status == HTTP_OK and check["available"]["version"] == version, check
    status, _answer = api("POST", "/api/updates/install")
    assert status == HTTP_NO_CONTENT
    wait_result(expected_result)
    wait_health(running_version)
    assert_preserved()
    if check_reload:
        wait_new_log_line(f"Serving display page for version {running_version}", log_offset)
    capture(f"04-update-{version}.png")


def uninstall() -> None:
    autostart = HOME / ".config" / "labwc" / "autostart"
    saved = json.loads(STATE.read_text(encoding="utf-8"))["autostart"]
    script = Path(PREFIX) / "uninstall"
    result = run([str(script)], timeout=120.0)
    assert result.returncode == 0, result.stderr + result.stdout
    assert (HOME / ".onesheet").is_dir()
    assert not Path(PREFIX).exists()
    if saved is None:
        assert not autostart.exists()
    else:
        assert autostart.read_text(encoding="utf-8") == saved
    say("uninstall: ok")


def phase_after_power_cut() -> None:
    current = INFO["current"]
    next_version = INFO["next"]
    bad_version = INFO["bad"]
    wait_health(current)
    wait_browser()
    wait_quiet()
    capture("03-after-power-cut.png")
    install = TEST_ROOT / "repos" / "current" / "site" / "install.sh"
    again = run(["bash", str(install), "--version", current], timeout=900.0)
    assert again.returncode == 0 and "Already up to date" in again.stdout, (
        again.stdout + again.stderr
    )
    say("second install: already up to date")
    update_to(next_version, f"Updated to {next_version}.", next_version, check_reload=True)
    say("good update: ok")
    update_to(
        bad_version,
        f"Version {bad_version} didn't start, so {next_version} is back.",
        next_version,
    )
    say("bad update rolled back: ok")
    uninstall()


def main() -> int:
    phase = sys.argv[1] if len(sys.argv) > 1 else ""
    if phase == "install":
        phase_install()
    elif phase == "after-boot":
        phase_after_boot()
    elif phase == "after-power-cut":
        phase_after_power_cut()
    else:
        sys.stderr.write(f"unknown phase: {phase}\n")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
