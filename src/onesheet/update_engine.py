"""One update attempt: install beside the old version, prove it, or roll back."""

from __future__ import annotations

import logging
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import httpx

from onesheet.log_files import configure_logging, logs_folder
from onesheet.update_files import (
    BACKUP_FILE,
    LOCK_FILE,
    PENDING_FILE,
    RESULT_FILE,
    UPDATE_LOG_NAME,
    UPDATE_WORK_FOLDER,
    LinkControl,
    PendingUpdate,
    ServiceControl,
    SystemService,
    UpdateLock,
    VersionLinks,
    backup_database,
    delete_older_versions,
    read_pending,
    remove_pending,
    remove_version,
    remove_work_folder,
    restore_database,
    write_pending,
    write_result,
)
from onesheet.update_network import (
    DEFAULT_HEALTH_URL,
    DEFAULT_RELEASE_URL,
    HEALTH_TIMEOUT_SECONDS,
    POLL_SECONDS,
    STAY_UP_SECONDS,
    HealthChecks,
    UpdateStopError,
    download_archive,
    ensure_free_space,
    extract_archive,
    playing,
    read_release,
    run_setup,
)
from onesheet.update_repair import remove_repair_script, write_repair_script
from onesheet.update_rollback import rollback_update
from onesheet.update_user_files import install_version_files
from onesheet.updates import (
    ReleaseInfo,
    UpdateResult,
    UpdateStatus,
    error_status,
    is_newer,
)
from onesheet.version import package_version

_LOGGER = logging.getLogger("onesheet.updater")
LOCK_WAIT_SECONDS = 2.0
LOCK_RETRY_SECONDS = 0.05


@dataclass(frozen=True)
class Updater:
    """One update attempt, with the outside world passed in for tests."""

    home: Path
    client: httpx.Client
    current_version: str = field(default_factory=package_version)
    service: ServiceControl | None = None
    links: LinkControl | None = None
    release_url: str = DEFAULT_RELEASE_URL
    health_url: str = DEFAULT_HEALTH_URL
    health_timeout: float = HEALTH_TIMEOUT_SECONDS
    stay_up_seconds: float = STAY_UP_SECONDS
    poll_interval: float = POLL_SECONDS
    clock: Callable[[], float] = time.monotonic
    sleep: Callable[[float], None] = time.sleep
    bash: str = "bash"

    @property
    def install_root(self) -> Path:
        return self.home / ".local" / "share" / "onesheet"

    @property
    def data_folder(self) -> Path:
        return self.home / ".onesheet"

    @property
    def versions_folder(self) -> Path:
        return self.install_root / "versions"

    @property
    def work_folder(self) -> Path:
        return self.data_folder / UPDATE_WORK_FOLDER

    @property
    def pending_path(self) -> Path:
        return self.data_folder / PENDING_FILE

    @property
    def result_path(self) -> Path:
        return self.data_folder / RESULT_FILE

    @property
    def log_path(self) -> Path:
        return logs_folder(self.home) / UPDATE_LOG_NAME

    def _service(self) -> ServiceControl:
        return self.service if self.service is not None else SystemService(self.home)

    def _links(self) -> LinkControl:
        return self.links if self.links is not None else VersionLinks(self.install_root)

    def _acquire_lock(self, lock: UpdateLock) -> bool:
        deadline = self.clock() + LOCK_WAIT_SECONDS
        while True:
            if lock.acquire():
                return True
            now = self.clock()
            if now >= deadline:
                return False
            self.sleep(min(LOCK_RETRY_SECONDS, deadline - now))

    def run(self) -> UpdateResult | None:
        """Run one update, returning None when another one is already running."""
        configure_logging(self.home, file_name=UPDATE_LOG_NAME)
        lock = UpdateLock(self.data_folder / LOCK_FILE)
        if not self._acquire_lock(lock):
            _LOGGER.warning("Another update is already running")
            return None
        try:
            return self._run_locked()
        finally:
            lock.release()

    def _run_locked(self) -> UpdateResult:
        current = self.current_version
        release: ReleaseInfo | None = None
        _LOGGER.info("Looking for an update from %s", self.release_url)
        try:
            release = read_release(self.client, self.release_url)
            if not is_newer(release.version, current):
                _LOGGER.info("Version %s is not newer than %s", release.version, current)
                return self._finish(UpdateStatus.NOTHING_NEWER, current, release.version)
            if playing(self.client, self.health_url):
                return self._finish(UpdateStatus.PLAYING, current, release.version)
            ensure_free_space(self.home)
            archive = download_archive(self.client, release, self.release_url, self.work_folder)
            folder = extract_archive(archive, release, self.work_folder)
            run_setup(self.bash, folder, self.home, release.version)
        except UpdateStopError as stop:
            _LOGGER.warning("Update stopped: %s", stop.status.value)
            remove_work_folder(self.work_folder)
            next_version = release.version if release is not None else None
            return self._finish(stop.status, current, next_version)
        except OSError as error:
            _LOGGER.exception("The update files could not be written")
            remove_work_folder(self.work_folder)
            next_version = release.version if release is not None else None
            return self._finish(error_status(error), current, next_version)
        if playing(self.client, self.health_url):
            remove_work_folder(self.work_folder)
            return self._finish(UpdateStatus.PLAYING, current, release.version)
        return self._activate(release, current)

    def _make_pending(self, release: ReleaseInfo, current: str) -> PendingUpdate:
        old_target = self._links().current_target() or (self.versions_folder / current)
        new_target = self.versions_folder / release.version
        old_kiosk = old_target / "onesheet-kiosk"
        new_kiosk = new_target / "onesheet-kiosk"
        changed = new_kiosk.exists() and (
            not old_kiosk.exists() or old_kiosk.read_bytes() != new_kiosk.read_bytes()
        )
        return PendingUpdate(
            old_version=current,
            new_version=release.version,
            old_target=str(old_target),
            new_target=str(new_target),
            database=str(self.data_folder / "onesheet.db"),
            backup=str(self.work_folder / BACKUP_FILE),
            kiosk_changed=changed,
        )

    def _activate(self, release: ReleaseInfo, current: str) -> UpdateResult:
        pending = self._make_pending(release, current)
        status = UpdateStatus.UNDONE
        try:
            write_pending(self.pending_path, pending)
            old_python = Path(pending.old_target).resolve() / "bin" / "python"
            write_repair_script(self.install_root, old_python)
            self._service().stop()
            backup_database(Path(pending.database), Path(pending.backup))
            install_version_files(self.home, self.install_root, Path(pending.new_target))
            self._service().daemon_reload()
            self._links().set_current(Path(pending.new_target))
            self._service().start()
            healthy = self._wait_healthy(release.version, self.health_timeout)
            if healthy:
                healthy = self._stays_up(release.version)
            if healthy:
                return self._complete(release, pending)
            _LOGGER.warning("Version %s did not stay up", release.version)
        except (OSError, sqlite3.Error) as error:
            status = error_status(error)
            _LOGGER.exception("The update could not be activated")
        return self._rollback(pending, status)

    def _complete(self, release: ReleaseInfo, pending: PendingUpdate) -> UpdateResult:
        remove_pending(self.pending_path)
        remove_repair_script(self.install_root)
        try:
            if pending.kiosk_changed:
                self._service().restart_browser()
        except OSError as error:
            _LOGGER.warning("The browser could not be restarted: %s", error)
        try:
            delete_older_versions(self.versions_folder, {pending.old_version, pending.new_version})
            remove_work_folder(self.work_folder)
        except OSError as error:
            _LOGGER.warning("Old versions could not all be removed: %s", error)
        _LOGGER.info("Updated from %s to %s", pending.old_version, release.version)
        return self._finish(UpdateStatus.DONE, pending.old_version, release.version)

    def _rollback(
        self,
        pending: PendingUpdate,
        status: UpdateStatus = UpdateStatus.UNDONE,
    ) -> UpdateResult:
        return rollback_update(self, pending, status)

    def _restore_pending_files(self, pending: PendingUpdate) -> None:
        self._links().set_current(Path(pending.old_target))
        restore_database(Path(pending.backup), Path(pending.database))
        if pending.new_version != pending.old_version:
            remove_version(self.versions_folder, pending.new_version)

    def recover(self) -> UpdateResult | None:
        """Repair an interrupted update before the service starts."""
        configure_logging(self.home, file_name=UPDATE_LOG_NAME)
        lock = UpdateLock(self.data_folder / LOCK_FILE)
        if not self._acquire_lock(lock):
            _LOGGER.info("An update is still running; leaving its files alone")
            return None
        try:
            try:
                pending = read_pending(self.pending_path)
            except ValueError as error:
                _LOGGER.error("The unfinished update record is damaged: %s", error)
                return None
            if pending is None:
                remove_repair_script(self.install_root)
                return None
            _LOGGER.warning(
                "Repairing interrupted update %s to %s",
                pending.old_version,
                pending.new_version,
            )
            self._restore_pending_files(pending)
            install_version_files(self.home, self.install_root, Path(pending.old_target))
            self._service().daemon_reload()
            remove_pending(self.pending_path)
            remove_work_folder(self.work_folder)
            remove_repair_script(self.install_root)
            return self._finish(UpdateStatus.UNDONE, pending.old_version, pending.new_version)
        except (OSError, sqlite3.Error):
            _LOGGER.exception("The interrupted update could not be repaired")
            return None
        finally:
            lock.release()

    def _health_checks(self) -> HealthChecks:
        return HealthChecks(
            self.client, self.health_url, self.clock, self.sleep, self.poll_interval
        )

    def _wait_healthy(self, version: str, timeout: float) -> bool:
        return self._health_checks().wait(version, timeout)

    def _stays_up(self, version: str) -> bool:
        return self._health_checks().stays_up(version, self.stay_up_seconds)

    def _finish(
        self,
        status: UpdateStatus,
        current: str,
        next_version: str | None = None,
    ) -> UpdateResult:
        result = UpdateResult(status, current, next_version)
        write_result(self.result_path, result)
        _LOGGER.info("Update result: %s", result.status.value)
        return result
