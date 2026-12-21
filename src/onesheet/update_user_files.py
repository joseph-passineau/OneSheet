"""Install a version's service files, uninstall script and kiosk autostart block."""

from __future__ import annotations

import shutil
from pathlib import Path

AUTOSTART_FILE = "autostart"
UNINSTALL_FILE = "uninstall"
AUTOSTART_START = "# OneSheet kiosk start"
AUTOSTART_END = "# OneSheet kiosk end"
AUTOSTART_RELATIVE = Path(".config") / "labwc" / "autostart"
SERVICES_RELATIVE = Path(".config") / "systemd" / "user"


def replace_autostart_block(path: Path, block: str) -> None:
    """Put the version's marked block into the user's autostart file, keeping other lines."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    kept: list[str] = []
    inside = False
    for line in lines:
        if line == AUTOSTART_START:
            inside = True
            continue
        if line == AUTOSTART_END:
            inside = False
            continue
        if not inside:
            kept.append(line)
    kept.extend(block.rstrip("\n").splitlines())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(kept) + "\n", encoding="utf-8", newline="\n")


def install_version_files(home: Path, install_root: Path, version_folder: Path) -> None:
    """Install the files kept in one version folder into the user's home."""
    services = home / SERVICES_RELATIVE
    services.mkdir(parents=True, exist_ok=True)
    for unit in sorted(version_folder.glob("*.service")):
        shutil.copy2(unit, services / unit.name)
    uninstall = version_folder / UNINSTALL_FILE
    if uninstall.is_file():
        destination = install_root / UNINSTALL_FILE
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(uninstall, destination)
        destination.chmod(0o755)
    autostart = version_folder / AUTOSTART_FILE
    if autostart.is_file():
        replace_autostart_block(home / AUTOSTART_RELATIVE, autostart.read_text(encoding="utf-8"))
