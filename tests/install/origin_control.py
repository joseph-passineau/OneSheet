"""Check and wait for the ARM test container's fake origin."""

from __future__ import annotations

import shlex
import subprocess
import time
from collections.abc import Callable

from arm_log import say

ORIGIN_TIMEOUT = 30.0
PORT_COMMAND = "ss -ltnp 'sport = :443'"
PORT_ERROR = "Port 443 is already in use on the runner"
ACTIVE_COMMAND = "systemctl is-active onesheet-origin.service"
JOURNAL_COMMAND = "journalctl -u onesheet-origin --no-pager"
RUNNING_STATES = {"active", "activating", "reloading"}
Runner = Callable[..., subprocess.CompletedProcess[str]]


def _output(completed: subprocess.CompletedProcess[str]) -> str:
    text = completed.stdout
    if completed.stderr:
        text += ("\n" if text and not text.endswith("\n") else "") + completed.stderr
    return text.strip()


def check_port_443(machine: str, run_container: Runner) -> None:
    completed = run_container(
        machine,
        ["/bin/sh", "-c", PORT_COMMAND],
        timeout=30.0,
        check=False,
    )
    text = _output(completed)
    say(f"Port 443 inside the container:\n{text}")
    if "LISTEN" in completed.stdout:
        raise RuntimeError(f"{PORT_ERROR}\n{text}")


def _print_journal(machine: str, run_container: Runner) -> None:
    try:
        completed = run_container(
            machine,
            ["/bin/sh", "-c", JOURNAL_COMMAND],
            timeout=30.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as error:
        say(f"Could not read onesheet-origin journal: {error}")
        return
    say(f"{JOURNAL_COMMAND}:\n{_output(completed)}")


def wait_for_origin(machine: str, release_url: str, run_container: Runner) -> None:
    deadline = time.monotonic() + ORIGIN_TIMEOUT
    while time.monotonic() < deadline:
        active = run_container(
            machine,
            ["/bin/sh", "-c", ACTIVE_COMMAND],
            timeout=10.0,
            check=False,
        )
        state = active.stdout.strip()
        if state not in RUNNING_STATES and active.returncode != 0:
            _print_journal(machine, run_container)
            raise RuntimeError("onesheet-origin.service stopped before it was ready.")
        probe = run_container(
            machine,
            [
                "/bin/bash",
                "-c",
                f"curl -fsS --max-time 2 {shlex.quote(release_url)} >/dev/null",
            ],
            timeout=10.0,
            check=False,
        )
        if probe.returncode == 0:
            return
        time.sleep(1.0)
    raise RuntimeError("The fake origin did not finish starting.")
