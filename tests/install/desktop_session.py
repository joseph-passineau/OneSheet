"""Wait for pi's desktop session in the ARM container and print LightDM details."""

from __future__ import annotations

import shlex
import subprocess
import time
from typing import Any, Protocol

from arm_log import say

DESKTOP_TIMEOUT = 120.0
DESKTOP_PATHS = ("/run/user/1000/bus", "/run/user/1000/wayland-0")
DESKTOP_ERROR = "The desktop session of pi did not start"
DIAGNOSTIC_COMMANDS = (
    ("systemctl status lightdm", ["systemctl", "status", "lightdm"]),
    ("loginctl list-sessions", ["loginctl", "list-sessions"]),
    ("loginctl show-seat seat0", ["loginctl", "show-seat", "seat0"]),
    (
        "journalctl -b -u lightdm --no-pager",
        ["journalctl", "-b", "-u", "lightdm", "--no-pager"],
    ),
)


class ContainerRunner(Protocol):
    def __call__(
        self,
        machine: str,
        argv: list[str],
        *,
        timeout: float = ...,
        check: bool = ...,
    ) -> subprocess.CompletedProcess[str]: ...


def _session_ready(machine: str, run_container: ContainerRunner) -> bool:
    checks = " && ".join(f"test -e {shlex.quote(path)}" for path in DESKTOP_PATHS)
    try:
        completed = run_container(
            machine,
            ["/bin/sh", "-c", checks],
            timeout=10.0,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return False
    return completed.returncode == 0


def _print_diagnostics(machine: str, run_container: ContainerRunner) -> None:
    for label, command in DIAGNOSTIC_COMMANDS:
        say(f"Desktop session diagnostics: {label}")
        try:
            completed = run_container(machine, command, timeout=30.0, check=False)
        except (OSError, subprocess.SubprocessError) as error:
            say(f"  could not run {label}: {error}")
            continue
        output = completed.stdout.rstrip()
        if output:
            say(output)
        error_text = completed.stderr.rstrip()
        if error_text:
            say(error_text)


def wait_for_desktop_session(
    machine: str, process: Any | None, run_container: ContainerRunner
) -> None:
    deadline = time.monotonic() + DESKTOP_TIMEOUT
    while time.monotonic() < deadline:
        if process is not None and process.poll() is not None:
            break
        if _session_ready(machine, run_container):
            return
        time.sleep(1.0)
    _print_diagnostics(machine, run_container)
    raise RuntimeError(DESKTOP_ERROR)
