"""The web service: pages, live updates and changes."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import partial
from http import HTTPStatus
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from onesheet.engine import Engine
from onesheet.matching import merge_same_title
from onesheet.runner import Clock, Runner
from onesheet.titles import TitleKind
from onesheet.tmdb import Catalog, CatalogError
from onesheet.tmdb import poster_url as tmdb_poster_url
from onesheet.web.address import AddressTracker, qr_svg
from onesheet.web.views import (
    CompanionOption,
    CompanionView,
    DisplayView,
    PosterUrl,
    build_companion_view,
    build_display_view,
    option_list,
)

TEMPLATES_FOLDER = Path(__file__).parent / "templates"
STATIC_FOLDER = Path(__file__).parent / "static"
CONTENT_EVENT = "content"
MAX_SEARCH_RESULTS = 20
TMDB_ERROR_MESSAGE = "TMDB could not be reached. Try again."
SAFE_METHODS = frozenset({"GET", "HEAD"})
HTTP_PORT = 80

_LOGGER = logging.getLogger(__name__)


class PickRequest(BaseModel):
    kind: TitleKind
    tmdb_id: int


@dataclass(frozen=True)
class WebOptions:
    port: int = HTTP_PORT
    address_tracker: AddressTracker | None = None


@dataclass
class _Context:
    engine: Engine
    catalog: Catalog
    clock: Clock
    runner: Runner
    tracker: AddressTracker
    templates: Jinja2Templates
    poster_url: PosterUrl
    port: int
    package_version: str


def _package_version() -> str:
    try:
        return version("onesheet")
    except PackageNotFoundError:
        return "unknown"


def companion_address(tracker: AddressTracker, port: int) -> str | None:
    """Return host or host:port, leaving out port 80."""
    host = tracker.address
    if host is None:
        return None
    if port == HTTP_PORT:
        return host
    return f"{host}:{port}"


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


def _catalog_error(error: CatalogError) -> HTTPException:
    _LOGGER.warning("TMDB request failed: %s", error)
    return HTTPException(status_code=HTTPStatus.BAD_GATEWAY, detail=TMDB_ERROR_MESSAGE)


async def _content_events(feed: Any) -> AsyncIterator[ServerSentEvent]:
    async for view in feed.listen():
        yield ServerSentEvent(data=view, event=CONTENT_EVENT)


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
        runner.display.close()
        runner.companion.close()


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


def _register_page_routes(app: FastAPI, context: _Context) -> None:
    @app.api_route("/", methods=["GET", "HEAD"], response_class=HTMLResponse)
    def companion_page(request: Request) -> Response:
        return context.templates.TemplateResponse(
            request, "companion.html", {"version": context.package_version}
        )

    @app.api_route("/display", methods=["GET", "HEAD"], response_class=HTMLResponse)
    def display_page(request: Request) -> Response:
        return context.templates.TemplateResponse(
            request, "display.html", {"version": context.package_version}
        )

    @app.get("/code.svg")
    def code_svg() -> Response:
        address = companion_address(context.tracker, context.port)
        if address is None:
            return Response(status_code=HTTPStatus.NOT_FOUND)
        return Response(content=qr_svg(address), media_type="image/svg+xml")


def _register_event_routes(app: FastAPI, context: _Context) -> None:
    @app.get("/events/display", response_class=EventSourceResponse)
    async def events_display() -> AsyncIterator[ServerSentEvent]:
        async for event in _content_events(context.runner.display):
            yield event

    @app.get("/events/companion", response_class=EventSourceResponse)
    async def events_companion() -> AsyncIterator[ServerSentEvent]:
        async for event in _content_events(context.runner.companion):
            yield event


def _register_search_route(app: FastAPI, context: _Context) -> None:
    @app.get("/api/search")
    async def api_search(name: str = "") -> list[CompanionOption]:
        term = name.strip()
        if not term:
            return []
        try:
            candidates = await asyncio.to_thread(context.catalog.search, term, None)
        except CatalogError as error:
            raise _catalog_error(error) from None
        distinct = merge_same_title(candidates)
        return option_list(distinct[:MAX_SEARCH_RESULTS], context.poster_url)


def _register_pick_routes(app: FastAPI, context: _Context) -> None:
    async def details_for(body: PickRequest) -> Any:
        try:
            return await asyncio.to_thread(context.catalog.details, body.kind, body.tmdb_id)
        except CatalogError as error:
            raise _catalog_error(error) from None

    @app.post("/api/pick", status_code=HTTPStatus.NO_CONTENT)
    async def api_pick(body: PickRequest) -> Response:
        title = await details_for(body)
        context.engine.pick(title, context.clock())
        context.runner.notify_change()
        return Response(status_code=HTTPStatus.NO_CONTENT)

    @app.post("/api/pick/pause", status_code=HTTPStatus.NO_CONTENT)
    async def api_pause() -> Response:
        context.engine.pause_pick(context.clock())
        context.runner.notify_change()
        return Response(status_code=HTTPStatus.NO_CONTENT)

    @app.post("/api/pick/resume", status_code=HTTPStatus.NO_CONTENT)
    async def api_resume() -> Response:
        context.engine.resume_pick(context.clock())
        context.runner.notify_change()
        return Response(status_code=HTTPStatus.NO_CONTENT)

    @app.post("/api/pick/end", status_code=HTTPStatus.NO_CONTENT)
    async def api_end() -> Response:
        context.engine.end_pick()
        context.runner.notify_change()
        return Response(status_code=HTTPStatus.NO_CONTENT)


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
    context = _Context(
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
    _register_page_routes(app, context)
    _register_event_routes(app, context)
    _register_search_route(app, context)
    _register_pick_routes(app, context)
    return app
