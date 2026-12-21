"""Put an old OneSheet version back after a failed update."""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path
from typing import TYPE_CHECKING

from onesheet.update_files import (
    PendingUpdate,
    remove_pending,
    remove_version,
    remove_work_folder,
    restore_database,
)
from onesheet.update_repair import remove_repair_script
from onesheet.update_user_files import install_version_files
from onesheet.updates import UpdateResult, UpdateStatus, error_status

if TYPE_CHECKING:
    from onesheet.update_engine import Updater

_LOGGER = logging.getLogger("onesheet.updater")


def put_back(
    updater: Updater,
    pending: PendingUpdate,
    status: UpdateStatus,
) -> tuple[bool, bool, UpdateStatus]:
    """Put the old link, database and service files back, in that order."""
    link_back = False
    try:
        updater._links().set_current(Path(pending.old_target))
        link_back = True
    except (OSError, sqlite3.Error) as error:
        _LOGGER.exception("The current link could not be rolled back")
        status = error_status(error)
    database_back = False
    try:
        restore_database(Path(pending.backup), Path(pending.database))
        database_back = True
    except (OSError, sqlite3.Error) as error:
        _LOGGER.exception("The database could not be restored")
        status = error_status(error)
    if link_back:
        try:
            install_version_files(updater.home, updater.install_root, Path(pending.old_target))
            updater._service().daemon_reload()
        except OSError as error:
            _LOGGER.warning("The old version's service files could not be installed: %s", error)
    return link_back, database_back, status


def rollback_update(
    updater: Updater,
    pending: PendingUpdate,
    status: UpdateStatus = UpdateStatus.UNDONE,
) -> UpdateResult:
    """Restore the old link and database, start it, then delete the new version."""
    _LOGGER.warning("Rolling back version %s to %s", pending.new_version, pending.old_version)
    try:
        updater._service().stop()
    except (OSError, sqlite3.Error) as error:
        _LOGGER.exception("The service could not be stopped for the rollback")
        status = error_status(error)
    link_back, database_back, status = put_back(updater, pending, status)
    try:
        updater._service().start()
    except (OSError, sqlite3.Error) as error:
        _LOGGER.exception("The old version could not be started")
        status = error_status(error)
    if link_back and database_back:
        finish_rollback(updater, pending)
        if not updater._wait_healthy(pending.old_version, updater.health_timeout):
            _LOGGER.warning("The old version did not answer after rolling back")
    else:
        _LOGGER.warning("The backup and unfinished update are kept for the next start")
    return updater._finish(status, pending.old_version, pending.new_version)


def finish_rollback(updater: Updater, pending: PendingUpdate) -> None:
    """Remove the unfinished record first, then the backup, repair script and new version."""
    try:
        remove_pending(updater.pending_path)
    except OSError as error:
        _LOGGER.warning("The unfinished update record could not be removed: %s", error)
    try:
        remove_work_folder(updater.work_folder)
    except OSError as error:
        _LOGGER.warning("The update backup could not be removed: %s", error)
    remove_repair_script(updater.install_root)
    if pending.new_version != pending.old_version:
        try:
            remove_version(updater.versions_folder, pending.new_version)
        except OSError as error:
            _LOGGER.warning("The new version could not be removed: %s", error)
