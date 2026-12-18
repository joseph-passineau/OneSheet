"""The web service: build the application around the engine and catalog."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import partial
from http import HTTPStatus
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from onesheet.engine import Engine
from onesheet.runner import Clock, Runner
from onesheet.tmdb import Catalog
from onesheet.tmdb import poster_url as tmdb_poster_url
from onesheet.web.address import AddressTracker
from onesheet.web.companion_view import CompanionView, build_companion_view
from onesheet.web.display_view import DisplayView, build_display_view
from onesheet.web.routes import (
    HTTP_PORT,
    TEMPLATES_FOLDER,
    Context,
    companion_address,
    register_routes,
)
from onesheet.web.view_parts import PosterUrl

STATIC_FOLDER = Path(__file__).parent / "static"
SAFE_METHODS = frozenset({"GET", "HEAD"})


@dataclass(frozen=True)
class WebOptions:
    port: int = HTTP_PORT
    address_tracker: AddressTracker | None = None


def _package_version() -> str:
    try:
        return version("onesheet")
    except PackageNotFoundError:
        return "unknown"


def _same_host_and_port(origin: str, host: str | None) -> bool:
    if host is None:
        return False
    try:
        origin_parts = urlsplit(origin)
        host_parts = urlsplit(f"//{host}")
    except ValueError:
        return False
    if (
        origin_parts.scheme not in ("http", "https")
        or not origin_parts.hostname
        or not host_parts.hostname
    ):
        return False
    if origin_parts.hostname.lower() != host_parts.hostname.lower():
        return False
    default_port = 443 if origin_parts.scheme == "https" else HTTP_PORT
    try:
        origin_port = origin_parts.port if origin_parts.port is not None else default_port
        host_port = host_parts.port if host_parts.port is not None else HTTP_PORT
    except ValueError:
        return False
    return origin_port == host_port


def _report_runner_done(app: FastAPI, task: asyncio.Task[None]) -> None:
    if task.cancelled():
        return
    error = task.exception()
    if error is None:
        return
    app.state.runner_failure = error
    callback: Callable[[BaseException], None] | None = getattr(app.state, "on_runner_failure", None)
    if callback is not None:
        callback(error)


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    tracker: AddressTracker = app.state.address_tracker
    runner: Runner = app.state.runner
    tracker.refresh()
    tracker_task = asyncio.create_task(tracker.run())
    runner_task = asyncio.create_task(runner.run())
    runner_task.add_done_callback(partial(_report_runner_done, app))
    try:
        yield
    finally:
        for task in (runner_task, tracker_task):
            task.cancel()
        await asyncio.gather(runner_task, tracker_task, return_exceptions=True)
        runner.close_feeds()


def _register_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def reject_cross_site_changes(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if request.method not in SAFE_METHODS:
            origin = request.headers.get("origin")
            if origin is not None and not _same_host_and_port(origin, request.headers.get("host")):
                return Response(status_code=HTTPStatus.FORBIDDEN)
        return await call_next(request)


def create_app(
    engine: Engine,
    catalog: Catalog,
    clock: Clock,
    poster_url: PosterUrl = tmdb_poster_url,
    options: WebOptions | None = None,
) -> FastAPI:
    """Build the application around the engine, catalog and clock."""
    settings = WebOptions() if options is None else options
    tracker = settings.address_tracker or AddressTracker()

    def build_views(state: Any, _now: Any) -> tuple[DisplayView, CompanionView]:
        address = companion_address(tracker, settings.port)
        return (
            build_display_view(state, poster_url, address),
            build_companion_view(state, poster_url),
        )

    runner = Runner(engine, catalog, clock, view_builder=build_views)
    app = FastAPI(
        title="OneSheet",
        lifespan=_lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.engine = engine
    app.state.catalog = catalog
    app.state.clock = clock
    app.state.runner = runner
    app.state.address_tracker = tracker
    app.state.runner_failure = None
    app.mount("/static", StaticFiles(directory=str(STATIC_FOLDER)), name="static")
    _register_middleware(app)
    context = Context(
        engine=engine,
        catalog=catalog,
        clock=clock,
        runner=runner,
        tracker=tracker,
        templates=Jinja2Templates(directory=str(TEMPLATES_FOLDER)),
        poster_url=poster_url,
        port=settings.port,
        package_version=_package_version(),
    )
    register_routes(app, context)
    return app
