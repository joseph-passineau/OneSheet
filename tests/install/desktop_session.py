"""Set up pi, start its desktop session in the ARM container and wait for it."""

from __future__ import annotations

import shlex
import subprocess
import time
from pathlib import Path
from typing import Any, Protocol

from arm_log import say

DESKTOP_TIMEOUT = 120.0
DESKTOP_PATHS = ("/run/user/1000/bus", "/run/user/1000/wayland-0")
DESKTOP_ERROR = "The desktop session of pi did not start"
USERCONF_SCRIPT = "/usr/lib/userconf-pi/userconf"
PI_USER = "pi"
PI_UID = "1000"
USER_ERROR = f"The user {PI_USER} was not created with uid {PI_UID}."
LABWC = "/usr/bin/labwc"
LOGIN_UNIT = "onesheet-labwc"
DESKTOP_ENVIRONMENT = (
    "WLR_BACKENDS=headless",
    "WLR_RENDERER=pixman",
    "WLR_LIBINPUT_NO_DEVICES=1",
)
USERNS_COMMAND = ["unshare", "--user", "--map-root-user", "true"]
USERNS_ERROR = "User namespaces are blocked inside the container"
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
        user: str | None = ...,
        timeout: float = ...,
        check: bool = ...,
    ) -> subprocess.CompletedProcess[str]: ...


def mask_service(root: Path, name: str) -> None:
    link = root / "etc" / "systemd" / "system" / name
    link.parent.mkdir(parents=True, exist_ok=True)
    link.unlink(missing_ok=True)
    link.symlink_to("/dev/null")


def set_up_user(machine: str, password_hash: str, run_container: ContainerRunner) -> None:
    run_container(
        machine,
        [USERCONF_SCRIPT, PI_USER, password_hash],
        timeout=120.0,
        check=True,
    )
    completed = run_container(
        machine,
        ["id", "-u", PI_USER],
        timeout=30.0,
        check=True,
    )
    if completed.stdout.strip() != PI_UID:
        raise RuntimeError(USER_ERROR)


def check_user_namespaces(machine: str, run_container: ContainerRunner) -> None:
    completed = run_container(
        machine,
        USERNS_COMMAND,
        user=PI_USER,
        timeout=30.0,
        check=False,
    )
    if completed.returncode != 0:
        detail = completed.stderr.strip() or completed.stdout.strip()
        message = USERNS_ERROR
        if detail:
            message += f": {detail}"
        raise RuntimeError(message)


def start_desktop(machine: str) -> None:
    command = [
        "systemd-run",
        "--machine",
        machine,
        "--uid",
        PI_USER,
        "--property=PAMName=login",
        f"--unit={LOGIN_UNIT}",
        "--collect",
        "--quiet",
    ]
    command += [f"--setenv={item}" for item in DESKTOP_ENVIRONMENT]
    command += ["--", LABWC]
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"Could not start pi's desktop session: {completed.stderr}")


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
