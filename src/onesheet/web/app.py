"""The web service: build the application around the engine and catalog."""

from __future__ import annotations

import asyncio
import logging
import sqlite3
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import partial
from http import HTTPStatus
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from onesheet.database import open_database, open_memory_database
from onesheet.display_content import Timing
from onesheet.engine import Engine
from onesheet.history import History
from onesheet.idle_updater import IdleCatalog, IdleConfig, IdleUpdater
from onesheet.play_counter import PlayCounter
from onesheet.runner import Clock, Runner, RunnerOptions
from onesheet.settings import SettingsStore
from onesheet.title_cache import TitleCache
from onesheet.tmdb import POSTER_LANGUAGE, Catalog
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
from onesheet.web.settings_routes import IdleService, SettingsContext
from onesheet.web.view_parts import PosterUrl

STATIC_FOLDER = Path(__file__).parent / "static"
SAFE_METHODS = frozenset({"GET", "HEAD"})
HISTORY_PURGE_INTERVAL_SECONDS = 60.0

_LOGGER = logging.getLogger(__name__)


class ServiceCatalog(Catalog, IdleCatalog, Protocol):
    """A catalog that can match titles and list releases."""


@dataclass(frozen=True)
class WebOptions:
    port: int = HTTP_PORT
    address_tracker: AddressTracker | None = None
    database_path: Path | None = None
    timing: Timing = Timing()
    poster_language: str = POSTER_LANGUAGE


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


async def _run_updater(updater: IdleUpdater) -> None:
    try:
        await updater.run()
    except asyncio.CancelledError:
        raise
    except Exception:
        _LOGGER.exception("The idle updater failed")
        raise


async def _purge_history_loop(history: History, clock: Clock, play_counter: PlayCounter) -> None:
    while True:
        await asyncio.sleep(HISTORY_PURGE_INTERVAL_SECONDS)
        try:
            history.purge(clock(), play_counter.current_title)
        except sqlite3.OperationalError as error:
            _LOGGER.warning("Could not purge the history: %s", error)


async def _run_purge(history: History, clock: Clock, play_counter: PlayCounter) -> None:
    try:
        await _purge_history_loop(history, clock, play_counter)
    except asyncio.CancelledError:
        raise
    except Exception:
        _LOGGER.exception("The history purge failed")
        raise


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    tracker: AddressTracker = app.state.address_tracker
    runner: Runner = app.state.runner
    updater: IdleUpdater = app.state.updater
    history: History = app.state.history
    clock: Clock = app.state.clock
    play_counter: PlayCounter = app.state.play_counter
    connection: sqlite3.Connection = app.state.database
    tracker.refresh()
    history.purge(clock(), play_counter.current_title)
    tracker_task = asyncio.create_task(tracker.run())
    runner_task = asyncio.create_task(runner.run())
    updater_task = asyncio.create_task(_run_updater(updater))
    purge_task = asyncio.create_task(_run_purge(history, clock, play_counter))
    for task in (runner_task, updater_task, purge_task):
        task.add_done_callback(partial(_report_runner_done, app))
    try:
        yield
    finally:
        await _stop_tasks((runner_task, updater_task, tracker_task, purge_task))
        runner.close_feeds()
        try:
            play = play_counter.finish(clock())
            if play is not None:
                history.save(play)
                _LOGGER.info("Saved play %r", play)
            history.purge(clock(), play_counter.current_title)
        finally:
            connection.close()


async def _stop_tasks(tasks: Sequence[asyncio.Task[None]]) -> None:
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


def _set_state(app: FastAPI, values: dict[str, Any]) -> None:
    for name, value in values.items():
        setattr(app.state, name, value)


def _make_view_builder(poster_url: PosterUrl, tracker: AddressTracker, port: int) -> Any:
    def build_views(state: Any, _now: Any) -> tuple[DisplayView, CompanionView]:
        address = companion_address(tracker, port)
        return (
            build_display_view(state, poster_url, address),
            build_companion_view(state, poster_url),
        )

    return build_views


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
    catalog: ServiceCatalog,
    clock: Clock,
    poster_url: PosterUrl = tmdb_poster_url,
    options: WebOptions | None = None,
) -> FastAPI:
    """Build the application around the engine, catalog and clock."""
    settings = WebOptions() if options is None else options
    tracker = settings.address_tracker or AddressTracker()
    connection = (
        open_memory_database()
        if settings.database_path is None
        else open_database(settings.database_path)
    )
    settings_store = SettingsStore(connection)
    history = History(connection)
    cache = TitleCache(connection)
    play_counter = PlayCounter(settings.timing)
    idle = IdleService(engine, history, settings_store, clock)
    idle.play_counter = play_counter
    updater = IdleUpdater(
        catalog,
        cache,
        clock,
        IdleConfig(
            settings=lambda: settings_store.settings.idle,
            history=history.titles,
            language=settings.poster_language,
            on_lists=idle.apply,
        ),
    )
    idle.updater = updater
    runner = Runner(
        engine,
        catalog,
        clock,
        RunnerOptions(
            view_builder=_make_view_builder(poster_url, tracker, settings.port),
            on_state=idle.on_state,
        ),
    )
    idle.runner = runner
    idle.refresh()
    app = FastAPI(
        title="OneSheet",
        lifespan=_lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    _set_state(
        app,
        {
            "engine": engine,
            "catalog": catalog,
            "clock": clock,
            "timing": settings.timing,
            "runner": runner,
            "updater": updater,
            "address_tracker": tracker,
            "database": connection,
            "history": history,
            "cache": cache,
            "play_counter": play_counter,
            "runner_failure": None,
        },
    )
    app.mount("/static", StaticFiles(directory=str(STATIC_FOLDER)), name="static")
    _register_middleware(app)
    settings_context = SettingsContext(
        settings_store=settings_store,
        history=history,
        cache=cache,
        updater=updater,
        refresh_idle=idle.refresh,
        clock=clock,
        poster_url=poster_url,
        language=settings.poster_language,
    )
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
        settings=settings_context,
    )
    register_routes(app, context)
    return app
