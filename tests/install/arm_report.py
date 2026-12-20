"""Progress lines, last command details and failure artifacts for the ARM test runner."""

from __future__ import annotations

import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

START = time.monotonic()
TAIL_LINES = 100
ONESHEET_LOGS = ("install.log", "update.log", "onesheet.log")
REPORT_ERRORS = (OSError, RuntimeError, subprocess.SubprocessError)
_LAST_COMMAND: dict[str, dict[str, Any] | None] = {"record": None}


def say(text: str) -> None:
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def step(name: str) -> None:
    elapsed = time.monotonic() - START
    say(f"[{time.strftime('%H:%M:%S')} +{elapsed:.1f}s] {name}")


def record_command(
    command: list[str],
    *,
    returncode: int | None,
    stdout: str,
    stderr: str,
    exception: str = "",
) -> None:
    _LAST_COMMAND["record"] = {
        "command": command,
        "returncode": returncode,
        "stdout": stdout,
        "stderr": stderr,
        "exception": exception,
    }


def last_command() -> dict[str, Any] | None:
    return _LAST_COMMAND["record"]


def _print_nspawn_tail(log_path: Path | None) -> None:
    if log_path is None or not log_path.exists():
        say("No nspawn.log was written.")
        return
    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    say(f"Last {TAIL_LINES} lines of nspawn.log:")
    for line in lines[-TAIL_LINES:]:
        say(line)


def _print_last_command() -> None:
    record = _LAST_COMMAND["record"]
    if record is None:
        say("No container command was tried.")
        return
    say("Last container command:")
    say("  " + " ".join(shlex.quote(str(part)) for part in record["command"]))
    if record["exception"]:
        say(f"  timeout: {record['exception']}")
    else:
        say(f"  exit code: {record['returncode']}")
    say(f"  output: {str(record['stdout']).rstrip()}")
    say(f"  error: {str(record['stderr']).rstrip()}")


def copy_pictures(rootfs_root: Path, artifacts: Path) -> None:
    source = rootfs_root / "opt" / "onesheet-test" / "pictures"
    artifacts.mkdir(parents=True, exist_ok=True)
    if not source.is_dir():
        return
    for path in source.iterdir():
        if path.is_file():
            shutil.copy2(path, artifacts / path.name)
    say(f"Pictures saved in {artifacts}")


def _copy_file(source: Path, destination: Path) -> None:
    try:
        if source.is_file():
            shutil.copy2(source, destination)
    except OSError as error:
        say(f"Could not copy {source}: {error}")


def _collect_journal(rootfs_root: Path, artifacts: Path) -> None:
    journal_dir = rootfs_root / "var" / "log" / "journal"
    destination = artifacts / "journal.txt"
    try:
        completed = subprocess.run(
            ["journalctl", f"--directory={journal_dir}", "--no-pager"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except OSError as error:
        destination.write_text(f"journalctl failed: {error}\n", encoding="utf-8")
        return
    text = completed.stdout
    if completed.stderr:
        text += ("\n" if text and not text.endswith("\n") else "") + completed.stderr
    destination.write_text(text, encoding="utf-8")


def collect_artifacts(
    rootfs_root: Path | None,
    artifacts: Path,
    log_path: Path | None,
) -> None:
    artifacts.mkdir(parents=True, exist_ok=True)
    if log_path is not None:
        _copy_file(log_path, artifacts / log_path.name)
    if rootfs_root is None:
        return
    logs = rootfs_root / "home" / "pi" / ".onesheet" / "logs"
    for name in ONESHEET_LOGS:
        _copy_file(logs / name, artifacts / name)
    copy_pictures(rootfs_root, artifacts)
    _collect_journal(rootfs_root, artifacts)


def report_failure(
    _error: BaseException,
    machine: Any | None,
    rootfs_root: Path | None,
    artifacts: Path,
) -> None:
    log_path = getattr(machine, "log_path", None) if machine is not None else None
    if log_path is None and rootfs_root is not None:
        log_path = rootfs_root.parent / "nspawn.log"
    _print_nspawn_tail(log_path)
    _print_last_command()
    try:
        collect_artifacts(rootfs_root, artifacts, log_path)
    except REPORT_ERRORS as error:
        say(f"Could not collect all failure details: {error}")


def report_failure_safely(
    error: BaseException,
    machine: Any | None,
    rootfs_root: Path | None,
    artifacts: Path,
) -> None:
    try:
        report_failure(error, machine, rootfs_root, artifacts)
    except REPORT_ERRORS as report_error:
        say(f"Could not report the failure: {report_error}")
