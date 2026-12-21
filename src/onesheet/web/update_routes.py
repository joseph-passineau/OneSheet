"""Routes for the Updates page: version, check for a release and install it."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from http import HTTPStatus
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel

from onesheet.background import run_in_daemon
from onesheet.update_files import LOCK_FILE, RESULT_FILE, read_result, update_is_running
from onesheet.update_network import (
    DEFAULT_RELEASE_URL,
    DEFAULT_RELEASES_API_URL,
    UpdateStopError,
    read_release,
    read_release_notes,
)
from onesheet.updates import UpdateResult, UpdateStatus, is_newer, result_sentence

UPDATE_HTTP_TIMEOUT = httpx.Timeout(30.0, connect=10.0)
INSTALL_START_ERROR = "The update could not start. Try again."
NOT_INSTALLED_MESSAGE = "Updates are not available here."

_LOGGER = logging.getLogger(__name__)


class AvailableUpdateView(BaseModel):
    version: str
    notes: str


class UpdateCheckView(BaseModel):
    result: str | None = None
    available: AvailableUpdateView | None = None


class UpdatesView(BaseModel):
    version: str
    installed: bool
    result: str | None = None
    busy: bool = False


@dataclass(frozen=True)
class UpdateRoutesContext:
    package_version: str
    installed: bool
    home: Path | None
    client: httpx.Client | None
    start_update: Callable[[], None]
    release_url: str = DEFAULT_RELEASE_URL
    releases_api_url: str = DEFAULT_RELEASES_API_URL

    def data_folder(self) -> Path | None:
        return None if self.home is None else self.home / ".onesheet"

    def result_text(self) -> str | None:
        folder = self.data_folder()
        if folder is None:
            return None
        result = read_result(folder / RESULT_FILE)
        return None if result is None else result_sentence(result)

    def clear_result(self) -> None:
        folder = self.data_folder()
        if folder is not None:
            (folder / RESULT_FILE).unlink(missing_ok=True)

    def busy(self) -> bool:
        folder = self.data_folder()
        return folder is not None and update_is_running(folder / LOCK_FILE)


def _lookup(context: UpdateRoutesContext, client: httpx.Client) -> UpdateCheckView:
    try:
        release = read_release(client, context.release_url)
    except UpdateStopError as stop:
        status = (
            stop.status
            if stop.status in {UpdateStatus.OFFLINE, UpdateStatus.FAILED}
            else UpdateStatus.FAILED
        )
        result = UpdateResult(status, context.package_version)
        return UpdateCheckView(result=result_sentence(result))
    if not is_newer(release.version, context.package_version):
        result = UpdateResult(UpdateStatus.NOTHING_NEWER, context.package_version, release.version)
        return UpdateCheckView(result=result_sentence(result))
    notes = read_release_notes(client, context.releases_api_url)
    return UpdateCheckView(available=AvailableUpdateView(version=release.version, notes=notes))


def _check_for_update(context: UpdateRoutesContext) -> UpdateCheckView:
    if context.client is not None:
        return _lookup(context, context.client)
    with httpx.Client(timeout=UPDATE_HTTP_TIMEOUT, follow_redirects=True) as client:
        return _lookup(context, client)


def _register_updates_value_route(app: FastAPI, context: UpdateRoutesContext) -> None:
    @app.get("/api/updates")
    async def api_updates() -> UpdatesView:
        return UpdatesView(
            version=context.package_version,
            installed=context.installed,
            result=context.result_text(),
            busy=context.busy(),
        )


def _register_updates_check_route(app: FastAPI, context: UpdateRoutesContext) -> None:
    @app.post("/api/updates/check")
    async def api_updates_check() -> UpdateCheckView:
        if not context.installed:
            return UpdateCheckView()
        return await run_in_daemon(partial(_check_for_update, context))


def _register_updates_install_route(app: FastAPI, context: UpdateRoutesContext) -> None:
    @app.post("/api/updates/install", status_code=HTTPStatus.NO_CONTENT)
    async def api_updates_install() -> Response:
        if not context.installed:
            raise HTTPException(status_code=HTTPStatus.NOT_FOUND, detail=NOT_INSTALLED_MESSAGE)
        try:
            context.clear_result()
            await run_in_daemon(context.start_update)
        except OSError as error:
            _LOGGER.warning("Could not start the updater service: %s", error)
            raise HTTPException(
                status_code=HTTPStatus.INTERNAL_SERVER_ERROR,
                detail=INSTALL_START_ERROR,
            ) from None
        return Response(status_code=HTTPStatus.NO_CONTENT)


def register_update_routes(app: FastAPI, context: UpdateRoutesContext) -> None:
    """Register the Updates page routes."""
    _register_updates_value_route(app, context)
    _register_updates_check_route(app, context)
    _register_updates_install_route(app, context)
