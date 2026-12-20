"""Progress lines and last-command tracking for the ARM test runner."""

from __future__ import annotations

import sys
import time
from typing import Any

START = time.monotonic()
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
