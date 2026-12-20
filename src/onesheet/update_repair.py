"""The small script that repairs an interrupted update with the old version's Python."""

from __future__ import annotations

import logging
import os
import shlex
from pathlib import Path

_LOGGER = logging.getLogger("onesheet.updater")
REPAIR_FILE = "repair-update"


def write_repair_script(install_root: Path, python: Path) -> None:
    """Write the repair launcher for the Python of the version that was running."""
    install_root.mkdir(parents=True, exist_ok=True)
    temporary = install_root / f".{REPAIR_FILE}-{os.getpid()}.tmp"
    command = shlex.quote(python.as_posix())
    temporary.write_text(
        f"#!/bin/sh\nexec {command} -m onesheet.updater --recover\n",
        encoding="utf-8",
        newline="\n",
    )
    temporary.chmod(0o755)
    os.replace(temporary, install_root / REPAIR_FILE)


def remove_repair_script(install_root: Path) -> None:
    """Remove the repair launcher when no interrupted update is left."""
    try:
        (install_root / REPAIR_FILE).unlink(missing_ok=True)
    except OSError as error:
        _LOGGER.warning("The repair script could not be removed: %s", error)
