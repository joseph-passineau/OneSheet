"""Routes for raw player diagnostics and the report archive."""

from __future__ import annotations

import asyncio
import json
import logging
import tempfile
import zipfile
from collections.abc import AsyncGenerator, Sequence
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from http import HTTPStatus
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from onesheet.background import run_in_daemon
from onesheet.diagnostics import (
    UNSAFE_REPORT_MESSAGE,
    Diagnostics,
    PlayerDiagnosticView,
    ReportContext,
    UnsafeReportError,
    build_report,
)
from onesheet.history import History
from onesheet.poster_store import PosterStore
from onesheet.runner import Clock
from onesheet.settings import SettingsStore
from onesheet.token_store import TokenStore
from onesheet.web.routes import Context

CHUNK_BYTES = 1024 * 1024
SEARCH_CHUNK_BYTES = 64 * 1024

_LOGGER = logging.getLogger(__name__)


class DiagnosticMessageView(BaseModel):
    type: str
    text: str


class DiagnosticPlayerView(BaseModel):
    id: str
    name: str
    app: str | None
    seconds_since_message: int | None
    title_reported: bool
    messages: list[DiagnosticMessageView]


@dataclass(frozen=True)
class DiagnosticsContext:
    app_version: str
    started_at: datetime
    clock: Clock
    settings_store: SettingsStore
    history: History
    poster_store: PosterStore
    diagnostics: Diagnostics
    token_store: TokenStore | None
    log_folder: Path | None


def diagnostics_folder(database_path: Path | None, log_folder: Path | None) -> Path | None:
    """Return the folder holding the service's log files."""
    if log_folder is not None:
        return log_folder
    if database_path is not None:
        return database_path.parent / "logs"
    return None


def _player_view(view: PlayerDiagnosticView) -> DiagnosticPlayerView:
    return DiagnosticPlayerView(
        id=view.id,
        name=view.name,
        app=view.app,
        seconds_since_message=view.seconds_since_message,
        title_reported=view.title_reported,
        messages=[
            DiagnosticMessageView(type=message_type, text=message_text)
            for message_type, message_text in view.messages
        ],
    )


def _secrets(context: DiagnosticsContext) -> list[str]:
    token_store = context.token_store
    token = token_store.token if token_store is not None else None
    secrets: list[str] = [token] if token else []
    pin = context.settings_store.load_pin()
    if pin is not None:
        secrets.extend([pin.hash, pin.salt])
    return secrets


def _archive_report(context: DiagnosticsContext) -> dict[str, object]:
    token_store = context.token_store
    return build_report(
        ReportContext(
            app_version=context.app_version,
            started_at=context.started_at,
            clock=context.clock,
            settings_store=context.settings_store,
            history=context.history,
            poster_store=context.poster_store,
            diagnostics=context.diagnostics,
            token=token_store.token if token_store is not None else None,
            pin=context.settings_store.load_pin(),
        )
    )


def _secret_bytes(secrets: Sequence[str]) -> list[bytes]:
    encoded: list[bytes] = []
    for secret in secrets:
        if not secret:
            continue
        value = secret.encode("utf-8")
        if value not in encoded:
            encoded.append(value)
    return encoded


def find_secret_in_archive(path: Path, secrets: Sequence[str]) -> str | None:
    """Return the archive member holding a secret, or None."""
    values = _secret_bytes(secrets)
    if not values:
        return None
    longest = max(len(value) for value in values)
    with zipfile.ZipFile(path) as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            carry = b""
            with archive.open(info) as member:
                while True:
                    chunk = member.read(SEARCH_CHUNK_BYTES)
                    if not chunk:
                        break
                    buffer = carry + chunk
                    if any(value in buffer for value in values):
                        return info.filename
                    carry = buffer[-(longest - 1) :] if longest > 1 else b""
    return None


def _write_archive(
    path: Path,
    report: dict[str, object],
    log_folder: Path | None,
    secrets: Sequence[str],
) -> None:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        if log_folder is not None and log_folder.is_dir():
            for log_file in sorted(log_folder.iterdir()):
                if log_file.is_file():
                    archive.write(log_file, f"logs/{log_file.name}")
        report_text = json.dumps(report, ensure_ascii=False, indent=2)
        archive.writestr("report.json", report_text.encode("utf-8"))
    problem = find_secret_in_archive(path, secrets)
    if problem is not None:
        _LOGGER.error("The report could not be made safely: a secret is in %s", problem)
        raise UnsafeReportError(problem)


def build_archive(
    report: dict[str, object],
    log_folder: Path | None,
    secrets: Sequence[str],
) -> Path:
    """Write the report ZIP into a temporary file and return its path."""
    descriptor, temporary = tempfile.mkstemp(prefix="onesheet-report-", suffix=".zip")
    temporary_path = Path(temporary)
    try:
        with open(descriptor, "wb"):
            pass
        _write_archive(temporary_path, report, log_folder, secrets)
        return temporary_path
    except BaseException:
        temporary_path.unlink(missing_ok=True)
        raise


async def stream_archive(path: Path) -> AsyncGenerator[bytes, None]:
    """Send the archive in chunks, deleting it when sent or disconnected."""
    try:
        with path.open("rb") as file:
            while True:
                chunk = await run_in_daemon(partial(file.read, CHUNK_BYTES))
                if not chunk:
                    break
                yield chunk
                await asyncio.sleep(0)
    finally:
        path.unlink(missing_ok=True)


def _cleanup_future(future: asyncio.Future[Path]) -> None:
    if future.cancelled() or future.exception() is not None:
        return
    future.result().unlink(missing_ok=True)


def _register_diagnostics_data_route(app: FastAPI, context: DiagnosticsContext) -> None:
    @app.get("/api/diagnostics/players")
    async def api_diagnostics_players() -> list[DiagnosticPlayerView]:
        views = context.diagnostics.views(context.clock())
        return [_player_view(view) for view in views]


def _register_diagnostics_archive_route(app: FastAPI, context: DiagnosticsContext) -> None:
    @app.get("/api/diagnostics")
    async def api_diagnostics() -> StreamingResponse:
        report = _archive_report(context)
        secrets = _secrets(context)
        future = run_in_daemon(partial(build_archive, report, context.log_folder, secrets))
        try:
            path = await future
        except UnsafeReportError:
            raise HTTPException(
                status_code=HTTPStatus.INTERNAL_SERVER_ERROR,
                detail=UNSAFE_REPORT_MESSAGE,
            ) from None
        except asyncio.CancelledError:
            future.add_done_callback(_cleanup_future)
            raise
        filename = f"onesheet-{context.clock().date().isoformat()}.zip"
        return StreamingResponse(
            stream_archive(path),
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )


def register_diagnostics_routes(app: FastAPI, context: Context) -> None:
    """Register the diagnostics data and report routes."""
    diagnostics = DiagnosticsContext(
        app_version=context.package_version,
        started_at=app.state.started_at,
        clock=context.clock,
        settings_store=context.settings.settings_store,
        history=context.settings.history,
        poster_store=context.poster_store,
        diagnostics=context.engine.diagnostics,
        token_store=context.settings.token_store,
        log_folder=app.state.log_folder,
    )
    _register_diagnostics_data_route(app, diagnostics)
    _register_diagnostics_archive_route(app, diagnostics)
