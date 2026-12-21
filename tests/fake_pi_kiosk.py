"""Made-up lock command for the installer tests."""

from __future__ import annotations

import os
import subprocess
from importlib import import_module
from pathlib import Path
from typing import Any, cast

from fake_pi_state import save_state

LOCK_EX = 0
LOCK_NB = 0
if os.name != "nt":
    _fcntl = cast(Any, import_module("fcntl"))
    LOCK_EX = int(_fcntl.LOCK_EX)
    LOCK_NB = int(_fcntl.LOCK_NB)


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
