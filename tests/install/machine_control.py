"""Check, stop and wait for the systemd-nspawn container used by the ARM tests."""

from __future__ import annotations

import subprocess
import time
from typing import Any

STOP_TIMEOUT = 60.0
POLL_SECONDS = 1.0


def is_registered(machine: str) -> bool:
    completed = subprocess.run(
        ["machinectl", "show", machine],
        capture_output=True,
        text=True,
        check=False,
    )
    return completed.returncode == 0


def ensure_not_registered(machine: str) -> None:
    if is_registered(machine):
        raise RuntimeError(f"The container {machine} is still registered.")


def wait_until_stopped(machine: str, process: Any | None) -> None:
    deadline = time.monotonic() + STOP_TIMEOUT
    while time.monotonic() < deadline:
        ended = process is None or process.poll() is not None
        if ended and not is_registered(machine):
            return
        time.sleep(POLL_SECONDS)
    raise RuntimeError(f"The container {machine} did not stop.")


def terminate(machine: str, process: Any | None) -> None:
    subprocess.run(["machinectl", "terminate", machine], check=False)
    wait_until_stopped(machine, process)
