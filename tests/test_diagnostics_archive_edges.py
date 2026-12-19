"""Tests for secret search across blocks and cancelled report builds."""

from __future__ import annotations

import asyncio
import threading
import zipfile
from contextlib import suppress
from pathlib import Path

import pytest
from fastapi.routing import APIRoute
from web_app_helpers import make_service_app

from onesheet.web import diagnostics_routes

MADE_UP_KEY = "made-up-split-diagnostics-key"


def test_a_secret_split_between_search_blocks_is_found(tmp_path: Path) -> None:
    path = tmp_path / "report.zip"
    prefix = b"x" * (diagnostics_routes.SEARCH_CHUNK_BYTES - 5)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("logs/onesheet.log", prefix + MADE_UP_KEY.encode("utf-8"))
    assert diagnostics_routes.find_secret_in_archive(path, [MADE_UP_KEY]) == "logs/onesheet.log"


def test_a_cancelled_report_deletes_the_archive_when_the_build_finishes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = make_service_app(tmp_path)
    route = next(
        item
        for item in app.routes
        if isinstance(item, APIRoute) and item.path == "/api/diagnostics"
    )
    path = tmp_path / "report.zip"
    started = threading.Event()
    release = threading.Event()

    def slow_build(_report: object, _logs: object, _secrets: object) -> Path:
        path.write_bytes(b"zip")
        started.set()
        release.wait(5)
        return path

    monkeypatch.setattr(diagnostics_routes, "build_archive", slow_build)

    async def scenario() -> None:
        try:
            task = asyncio.create_task(route.endpoint())
            assert await asyncio.to_thread(started.wait, 5)
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            release.set()
            async with asyncio.timeout(5):
                while path.exists():
                    await asyncio.sleep(0.01)
        finally:
            release.set()
            app.state.database.close()

    asyncio.run(scenario())
