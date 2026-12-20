"""Files, locks and systemd work for OneSheet updates."""

from __future__ import annotations

import contextlib
import json
import logging
import os
import shutil
import signal
import sqlite3
import subprocess
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from importlib import import_module
from pathlib import Path
from typing import Any, Protocol, cast

from onesheet.updates import UpdateResult

_LOGGER = logging.getLogger(__name__)
UPDATE_WORK_FOLDER = "update"
PENDING_FILE = "update-pending.json"
RESULT_FILE = "update-result.json"
LOCK_FILE = "update.lock"
BACKUP_FILE = "onesheet.db.backup"
UPDATE_LOG_NAME = "update.log"
KIOSK_PID_FILE = "onesheet-kiosk.pid"
DEFAULT_RELOAD_SIGNAL = 10
RELOAD_SIGNAL = getattr(signal, "SIGUSR1", DEFAULT_RELOAD_SIGNAL)

if os.name == "nt":
    _lock_module = cast(Any, import_module("msvcrt"))
else:
    _lock_module = cast(Any, import_module("fcntl"))


class ServiceControl(Protocol):
    def stop(self) -> None: ...

    def start(self) -> None: ...

    def restart_browser(self) -> None: ...

    def daemon_reload(self) -> None: ...


class LinkControl(Protocol):
    def current_target(self) -> Path | None: ...

    def set_current(self, target: Path) -> None: ...


class UpdateLock:
    """Keep two updaters from running at the same time."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._file: Any = None

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = self.path.open("a+b")
        if os.name == "nt":
            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b"0")
                handle.flush()
            handle.seek(0)
            try:
                _lock_module.locking(handle.fileno(), _lock_module.LK_NBLCK, 1)
            except OSError:
                handle.close()
                return False
        else:
            try:
                _lock_module.flock(handle.fileno(), _lock_module.LOCK_EX | _lock_module.LOCK_NB)
            except OSError:
                handle.close()
                return False
        self._file = handle
        return True

    def release(self) -> None:
        if self._file is not None:
            self._file.close()
            self._file = None


class SystemService:
    """Run the user service and browser for the updater."""

    def __init__(self, home: Path) -> None:
        self.home = home
        self.root = home / ".local" / "share" / "onesheet"

    def _systemctl(self, *args: str) -> None:
        completed = subprocess.run(
            ["systemctl", "--user", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if completed.returncode != 0:
            _LOGGER.warning(
                "systemctl --user %s failed: %s",
                " ".join(args),
                completed.stderr.strip() or completed.stdout.strip(),
            )

    def stop(self) -> None:
        self._systemctl("stop", "onesheet.service")

    def start(self) -> None:
        self._systemctl("start", "onesheet.service")

    def daemon_reload(self) -> None:
        self._systemctl("daemon-reload")

    def restart_browser(self) -> None:
        runtime = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp")
        try:
            pid = int((runtime / KIOSK_PID_FILE).read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            return
        try:
            os.kill(pid, RELOAD_SIGNAL)
        except OSError as error:
            _LOGGER.warning("The kiosk browser could not be restarted: %s", error)


class VersionLinks:
    """The current link beside the installed versions."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.link = root / "current"

    def current_target(self) -> Path | None:
        if not self.link.is_symlink():
            return None
        target = Path(os.readlink(self.link))
        return target if target.is_absolute() else self.root / target

    def set_current(self, target: Path) -> None:
        temporary = self.root / f".current-{os.getpid()}.tmp"
        if temporary.exists() or temporary.is_symlink():
            temporary.unlink()
        os.symlink(target, temporary, target_is_directory=True)
        os.replace(temporary, self.link)


@dataclass(frozen=True)
class PendingUpdate:
    old_version: str
    new_version: str
    old_target: str
    new_target: str
    database: str
    backup: str
    kiosk_changed: bool


def _write_json(path: Path, data: Mapping[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    os.replace(temporary, path)


def write_pending(path: Path, pending: PendingUpdate) -> None:
    _write_json(path, asdict(pending))


def read_pending(path: Path) -> PendingUpdate | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError:
        return None
    if not isinstance(data, dict):
        raise ValueError("The unfinished update record is not an object.")
    try:
        pending = PendingUpdate(
            old_version=str(data["old_version"]),
            new_version=str(data["new_version"]),
            old_target=str(data["old_target"]),
            new_target=str(data["new_target"]),
            database=str(data["database"]),
            backup=str(data["backup"]),
            kiosk_changed=bool(data["kiosk_changed"]),
        )
    except KeyError as error:
        raise ValueError(f"The unfinished update record has no {error}.") from None
    return pending


def remove_pending(path: Path) -> None:
    with contextlib.suppress(FileNotFoundError):
        path.unlink()


def write_result(path: Path, result: UpdateResult) -> None:
    _write_json(path, result.to_dict())


def read_result(path: Path) -> UpdateResult | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return UpdateResult.from_dict(data)
    except (OSError, ValueError):
        return None


def _copy_sqlite(source: Path | None, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f"{destination.name}.tmp")
    temporary.unlink(missing_ok=True)
    source_connection = sqlite3.connect(source) if source is not None and source.exists() else None
    destination_connection = sqlite3.connect(temporary)
    try:
        if source_connection is not None:
            source_connection.backup(destination_connection)
    finally:
        destination_connection.close()
        if source_connection is not None:
            source_connection.close()
    os.replace(temporary, destination)


def backup_database(source: Path, backup: Path) -> None:
    _copy_sqlite(source, backup)


def restore_database(backup: Path, destination: Path) -> None:
    if not backup.exists():
        return
    temporary = destination.with_name(f"{destination.name}.restore")
    _copy_sqlite(backup, temporary)
    for suffix in ("", "-wal", "-shm"):
        Path(f"{destination}{suffix}").unlink(missing_ok=True)
    os.replace(temporary, destination)


def remove_version(versions_folder: Path, version: str) -> None:
    target = versions_folder / version
    if target.is_dir():
        shutil.rmtree(target)


def delete_older_versions(versions_folder: Path, keep: set[str]) -> None:
    if not versions_folder.is_dir():
        return
    for path in versions_folder.iterdir():
        if path.is_dir() and path.name not in keep:
            shutil.rmtree(path)


def remove_work_folder(folder: Path) -> None:
    if folder.is_dir():
        shutil.rmtree(folder)


def update_is_running(lock_path: Path) -> bool:
    """Say whether an updater currently holds its lock file."""
    if not lock_path.exists():
        return False
    lock = UpdateLock(lock_path)
    if lock.acquire():
        lock.release()
        return False
    return True


def start_updater_service() -> None:
    """Ask systemd to start the separate updater service without waiting."""
    completed = subprocess.run(
        ["systemctl", "--user", "start", "--no-block", "onesheet-update.service"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if completed.returncode != 0:
        detail = completed.stderr.strip() or completed.stdout.strip()
        raise OSError(detail or "Could not start the update service.")
