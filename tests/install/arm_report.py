"""Failure details and artifacts for the ARM test runner."""

from __future__ import annotations

import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Any

import image_system
from arm_log import last_command, say

TAIL_LINES = 100
ONESHEET_LOGS = ("install.log", "update.log", "onesheet.log")
REPORT_ERRORS = (OSError, RuntimeError, subprocess.SubprocessError)
JOURNAL_COMMAND = ["journalctl", "-b", "--no-pager"]
JOURNAL_TIMEOUT = 60.0


def _print_nspawn_tail(log_path: Path | None) -> None:
    if log_path is None or not log_path.exists():
        say("No nspawn.log was written.")
        return
    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    say(f"Last {TAIL_LINES} lines of nspawn.log:")
    for line in lines[-TAIL_LINES:]:
        say(line)


def _print_last_command() -> None:
    record = last_command()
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


def _copy_lightdm_logs(rootfs_root: Path, artifacts: Path) -> None:
    source = rootfs_root / "var" / "log" / "lightdm"
    if not source.is_dir():
        return
    try:
        shutil.copytree(source, artifacts / "lightdm", dirs_exist_ok=True)
    except OSError as error:
        say(f"Could not copy {source}: {error}")


def _container_running(machine: Any | None) -> bool:
    process = getattr(machine, "process", None) if machine is not None else None
    return process is not None and process.poll() is None


def _write_journal(destination: Path, stdout: str, stderr: str) -> None:
    text = stdout
    if stderr:
        text += ("\n" if text and not text.endswith("\n") else "") + stderr
    destination.write_text(text, encoding="utf-8")


def _collect_container_journal(destination: Path) -> None:
    try:
        completed = image_system.container_run(
            image_system.MACHINE,
            JOURNAL_COMMAND,
            timeout=JOURNAL_TIMEOUT,
            check=False,
        )
    except REPORT_ERRORS as error:
        destination.write_text(f"journalctl failed: {error}\n", encoding="utf-8")
        return
    _write_journal(destination, completed.stdout, completed.stderr)


def _collect_folder_journal(rootfs_root: Path, destination: Path) -> None:
    journal_dir = rootfs_root / "var" / "log" / "journal"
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
    _write_journal(destination, completed.stdout, completed.stderr)


def _collect_journal(rootfs_root: Path, artifacts: Path, machine: Any | None) -> None:
    destination = artifacts / "journal.txt"
    if _container_running(machine):
        _collect_container_journal(destination)
        return
    _collect_folder_journal(rootfs_root, destination)


def collect_artifacts(
    rootfs_root: Path | None,
    artifacts: Path,
    log_path: Path | None,
    machine: Any | None,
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
    _copy_lightdm_logs(rootfs_root, artifacts)
    _collect_journal(rootfs_root, artifacts, machine)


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
        collect_artifacts(rootfs_root, artifacts, log_path, machine)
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
