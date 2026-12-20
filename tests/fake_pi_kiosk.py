"""Made-up browser, lock and sleep commands for the installer tests."""

from __future__ import annotations

import os
import signal
import subprocess
import time
from importlib import import_module
from pathlib import Path
from typing import Any, cast

from fake_pi_state import load_state, save_state

LOCK_EX = 0
LOCK_NB = 0
if os.name != "nt":
    _fcntl = cast(Any, import_module("fcntl"))
    LOCK_EX = int(_fcntl.LOCK_EX)
    LOCK_NB = int(_fcntl.LOCK_NB)


def command_sleep(state: dict[str, Any], _args: list[str]) -> None:
    delay = float(state.get("sleep_delay", 0))
    if delay > 0:
        time.sleep(delay)


def command_sync(_state: dict[str, Any], _args: list[str]) -> None:
    return


def command_chromium(state: dict[str, Any], args: list[str]) -> None:
    if state.get("chromium_alive"):
        state["chromium_overlap"] = True
    calls = state.setdefault("chromium_calls", [])
    calls.append(args)
    state["chromium_alive"] = True
    state["chromium_pid"] = os.getpid()
    count = len(calls)
    exit_after = int(state.get("chromium_exit_after", 0))
    if count <= exit_after or not state.get("chromium_block"):
        state["chromium_alive"] = False
        save_state(state)
        return

    def stop(_signum: int, _frame: Any) -> None:
        state["chromium_alive"] = False
        save_state(state)
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    save_state(state)
    try:
        time.sleep(60)
    finally:
        current = load_state()
        current["chromium_alive"] = False
        save_state(current)


def _lock_file(file: Any) -> bool:
    if os.name == "nt":
        msvcrt = cast(Any, import_module("msvcrt"))
        file.seek(0)
        if not file.read(1):
            file.write(b"0")
            file.flush()
        file.seek(0)
        try:
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return False
        return True
    fcntl = cast(Any, import_module("fcntl"))
    try:
        fcntl.flock(file.fileno(), LOCK_EX | LOCK_NB)
    except OSError:
        return False
    return True


def command_flock(state: dict[str, Any], args: list[str]) -> None:
    words = [arg for arg in args if arg != "-n"]
    lock_path = Path(words[0])
    command = words[1:]
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+b") as lock_file:
        if not _lock_file(lock_file):
            raise SystemExit(1)
        save_state(state)
        completed = subprocess.run([os.environ["REAL_BASH"], *command], check=False)
        raise SystemExit(completed.returncode)
