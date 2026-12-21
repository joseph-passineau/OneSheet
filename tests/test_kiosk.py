"""Tests for the full-screen kiosk script with a made-up browser."""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, cast

from installer_helpers import REPO, FakePi, bash_path

KIOSK = REPO / "packaging" / "onesheet-kiosk"
HEALTH_URL = "http://127.0.0.1:8080/api/health"
DISPLAY_URL = "http://127.0.0.1:8080/display"
PROFILE_PATH = ".local/share/onesheet/browser-profile"
HEALTH_TRIES = 3
BROWSER_RUNS = 2
STILL_ACTIVE = 259


def _process_alive(pid: int) -> bool:
    if sys.platform == "win32":
        kernel32: Any = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        code = ctypes.c_ulong()
        kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        kernel32.CloseHandle(handle)
        return bool(code.value == STILL_ACTIVE)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _stop_kiosk(pi: FakePi, process: subprocess.Popen[str]) -> None:
    result = pi.run_script(KIOSK, ["--exit"])
    assert result.returncode == 0
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def _first_chromium_arguments(state: dict[str, Any]) -> list[str]:
    calls = cast(list[list[str]], state["chromium_calls"])
    return calls[0]


def test_kiosk_waits_for_health_then_starts_chromium_with_its_profile(
    tmp_path: Path,
) -> None:
    pi = FakePi(tmp_path)
    pi.update_state(health_fail_times=2, chromium_block=True, sleep_delay=0.01)
    process = pi.start_script(KIOSK)
    try:
        state = pi.wait_for_state(
            lambda item: len(cast(list[object], item.get("chromium_calls", []))) >= 1
        )
        calls = cast(list[list[str]], state["calls"])
        first_chromium = next(index for index, call in enumerate(calls) if call[0] == "chromium")
        health_calls = [
            call
            for call in calls[:first_chromium]
            if call[0] == "curl" and HEALTH_URL in " ".join(call)
        ]
        assert len(health_calls) >= HEALTH_TRIES
        args = _first_chromium_arguments(state)
        assert "--kiosk" in args
        assert DISPLAY_URL in args
        assert any(arg.startswith("--user-data-dir=") for arg in args)
        assert (pi.home / PROFILE_PATH).is_dir()
        assert "--disable-session-crashed-bubble" in args
        assert "--hide-crash-restore-bubble" in args
        assert "--no-first-run" in args
    finally:
        _stop_kiosk(pi, process)


def test_a_stopped_browser_starts_again_after_three_seconds(tmp_path: Path) -> None:
    pi = FakePi(tmp_path)
    pi.update_state(
        chromium_block=True,
        chromium_exit_after=1,
        sleep_delay=0.02,
    )
    process = pi.start_script(KIOSK)
    try:
        state = pi.wait_for_state(
            lambda item: len(cast(list[object], item.get("chromium_calls", []))) >= BROWSER_RUNS
        )
        calls = cast(list[list[str]], state["calls"])
        chromium_indexes = [index for index, call in enumerate(calls) if call[0] == "chromium"]
        between = calls[chromium_indexes[0] + 1 : chromium_indexes[1]]
        assert any(call[0] == "sleep" and "3" in call for call in between)
    finally:
        _stop_kiosk(pi, process)


def test_a_usr1_signal_reloads_the_current_kiosk_and_keeps_the_lock(tmp_path: Path) -> None:
    pi = FakePi(tmp_path)
    current = pi.home / ".local" / "share" / "onesheet" / "current"
    current.mkdir(parents=True)
    installed = current / "onesheet-kiosk"
    installed.write_bytes(KIOSK.read_bytes())
    installed.chmod(0o755)
    pi.update_state(chromium_block=True, sleep_delay=0.02)
    process = pi.start_script(KIOSK)
    try:
        pi.wait_for_state(lambda item: len(cast(list[object], item.get("chromium_calls", []))) >= 1)
        pid_file = pi.runtime / "onesheet-kiosk.pid"
        pid = pid_file.read_text(encoding="utf-8").strip()
        sent = subprocess.run(
            [bash_path(), "-c", f"kill -USR1 {pid}"],
            env=pi.environment(),
            capture_output=True,
            text=True,
            check=False,
        )
        assert sent.returncode == 0, sent.stderr
        state = pi.wait_for_state(
            lambda item: len(cast(list[object], item.get("chromium_calls", []))) >= BROWSER_RUNS
        )
        assert state.get("chromium_overlap") is not True
        assert pid_file.read_text(encoding="utf-8").strip() == pid
        assert process.poll() is None
        second = pi.run_script(KIOSK)
        assert second.returncode != 0
    finally:
        _stop_kiosk(pi, process)


def test_only_one_kiosk_runs_and_exit_stops_the_browser(tmp_path: Path) -> None:
    pi = FakePi(tmp_path)
    pi.update_state(chromium_block=True)
    first = pi.start_script(KIOSK)
    try:
        pi.wait_for_state(lambda item: item.get("chromium_alive") is True)
        second = pi.run_script(KIOSK)
        assert second.returncode != 0
        assert len(cast(list[object], pi.state().get("chromium_calls", []))) == 1
        exit_result = pi.run_script(KIOSK, ["--exit"])
        assert exit_result.returncode == 0
        first.wait(timeout=10)
        assert first.returncode is not None
        final = pi.state()
        pid = final.get("chromium_pid")
        assert final.get("chromium_alive", False) is False or (
            isinstance(pid, int) and not _process_alive(pid)
        )
    finally:
        if first.poll() is None:
            _stop_kiosk(pi, first)
