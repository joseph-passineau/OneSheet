"""The web service: build the application around the engine and catalog."""

from __future__ import annotations

import logging
import sqlite3
import tempfile
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any, Protocol

import httpx
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from onesheet.database import open_database, open_memory_database
from onesheet.display_content import Timing
from onesheet.engine import Engine
from onesheet.history import History
from onesheet.idle_updater import IdleCatalog, IdleConfig, IdleUpdater
from onesheet.live_catalog import LiveCatalog
from onesheet.pin import PinService
from onesheet.play_counter import PlayCounter
from onesheet.poster_keeper import PosterKeeper, PosterKeeperConfig
from onesheet.poster_store import PosterStore
from onesheet.runner import Clock, Runner, RunnerOptions
from onesheet.settings import Settings, SettingsStore
from onesheet.title_cache import TitleCache
from onesheet.tmdb import Catalog, create_image_client
from onesheet.tmdb import poster_url as tmdb_poster_url
from onesheet.token_store import TokenStore
from onesheet.web.address import AddressTracker
from onesheet.web.companion_view import CompanionView, build_companion_view
from onesheet.web.diagnostics_routes import diagnostics_folder, register_diagnostics_routes
from onesheet.web.display_view import DisplaySetup, DisplayView, build_display_view
from onesheet.web.idle_service import IdleService
from onesheet.web.lifespan import lifespan
from onesheet.web.origin import register_origin_middleware
from onesheet.web.pin_routes import register_pin_routes
from onesheet.web.routes import (
    HTTP_PORT,
    TEMPLATES_FOLDER,
    Context,
    companion_address,
    register_routes,
)
from onesheet.web.settings_routes import SettingsContext
from onesheet.web.setup_routes import CompanionPresence
from onesheet.web.view_parts import PosterUrl

STATIC_FOLDER = Path(__file__).parent / "static"

_LOGGER = logging.getLogger(__name__)


class ServiceCatalog(Catalog, IdleCatalog, Protocol):
    """A catalog that can match titles and list releases."""


@dataclass(frozen=True)
class WebOptions:
    port: int = HTTP_PORT
    address_tracker: AddressTracker | None = None
    database_path: Path | None = None
    timing: Timing = Timing()
    poster_language: str | None = None
    poster_folder: Path | None = None
    poster_store: PosterStore | None = None
    image_client: httpx.Client | None = None
    display_poster_url: PosterUrl | None = None
    token_store: TokenStore | None = None
    log_folder: Path | None = None


def service_poster_url(path: str, _size: str) -> str:
    """Serve display posters from this service's poster folder."""
    return f"/posters{path}" if path.startswith("/") else f"/posters/{path}"


def _safe_settings(store: SettingsStore) -> Settings:
    try:
        return store.settings
    except sqlite3.OperationalError as error:
        _LOGGER.warning("Could not read the settings for a view: %s", error)
        return Settings()


def _package_version() -> str:
    try:
        return version("onesheet")
    except PackageNotFoundError:
        return "unknown"


def _make_poster_store(
    settings: WebOptions,
) -> tuple[PosterStore, httpx.Client, bool, PosterUrl]:
    if settings.poster_store is not None:
        store = settings.poster_store
    else:
        if settings.poster_folder is not None:
            poster_folder = settings.poster_folder
        elif settings.database_path is not None:
            poster_folder = settings.database_path.parent / "posters"
        else:
            poster_folder = Path(tempfile.mkdtemp(prefix="onesheet-posters-"))
        store = PosterStore(poster_folder)
    client = settings.image_client if settings.image_client is not None else create_image_client()
    display_url = settings.display_poster_url or service_poster_url
    return store, client, settings.image_client is None, display_url


def _set_state(app: FastAPI, values: dict[str, Any]) -> None:
    for name, value in values.items():
        setattr(app.state, name, value)


def _register_routes_and_pin(
    app: FastAPI,
    context: Context,
    pin: PinService,
    settings_store: SettingsStore,
) -> None:
    register_routes(app, context)
    register_pin_routes(app, pin, settings_store)
    register_diagnostics_routes(app, context)


@dataclass(frozen=True)
class _ViewParts:
    display_poster_url: PosterUrl
    companion_poster_url: PosterUrl
    tracker: AddressTracker
    port: int
    settings_store: SettingsStore
    presence: CompanionPresence


def _make_view_builder(parts: _ViewParts) -> Any:
    def build_views(state: Any, now: Any) -> tuple[DisplayView, CompanionView]:
        address = companion_address(parts.tracker, parts.port)
        settings = _safe_settings(parts.settings_store)
        display = build_display_view(
            state,
            parts.display_poster_url,
            address,
            settings.screen.rotation,
            setup=DisplaySetup(
                done=settings.setup.done,
                phone_present=parts.presence.is_present(now),
            ),
        )
        return display, build_companion_view(state, parts.companion_poster_url, settings)

    return build_views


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
    language = (
        settings.poster_language
        if settings.poster_language is not None
        else settings_store.settings.language.posters.value
    )
    if isinstance(catalog, LiveCatalog) and settings.token_store is not None:
        catalog.use(settings.token_store.token, language)
    presence, pin_service = CompanionPresence(clock), PinService(settings_store, clock)
    play_counter = PlayCounter(settings.timing)
    poster_store, image_client, owns_image_client, display_poster_url = _make_poster_store(settings)
    idle = IdleService(engine, history, settings_store, clock)
    idle.play_counter = play_counter
    idle.poster_store = poster_store
    updater = IdleUpdater(
        catalog,
        cache,
        clock,
        IdleConfig(
            settings=lambda: settings_store.settings.idle,
            history=history.titles,
            language=language,
            on_lists=idle.apply,
        ),
    )
    idle.updater = updater
    keeper = PosterKeeper(
        poster_store,
        image_client,
        clock,
        PosterKeeperConfig(
            playing=lambda: idle.playing_title,
            idle=lambda: idle.posters,
            on_poster=idle.poster_arrived,
        ),
    )
    idle.poster_keeper = keeper
    runner = Runner(
        engine,
        catalog,
        clock,
        RunnerOptions(
            view_builder=_make_view_builder(
                _ViewParts(
                    display_poster_url=display_poster_url,
                    companion_poster_url=poster_url,
                    tracker=tracker,
                    port=settings.port,
                    settings_store=settings_store,
                    presence=presence,
                )
            ),
            on_state=idle.on_state,
        ),
    )
    idle.runner = runner
    idle.refresh()
    app = FastAPI(
        title="OneSheet",
        lifespan=lifespan,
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
            "idle_service": idle,
            "updater": updater,
            "address_tracker": tracker,
            "database": connection,
            "history": history,
            "cache": cache,
            "play_counter": play_counter,
            "poster_store": poster_store,
            "poster_keeper": keeper,
            "image_client": image_client,
            "owns_image_client": owns_image_client,
            "token_store": settings.token_store,
            "log_folder": diagnostics_folder(settings.database_path, settings.log_folder),
            "started_at": clock(),
            "runner_failure": None,
        },
    )
    app.mount("/static", StaticFiles(directory=str(STATIC_FOLDER)), name="static")
    register_origin_middleware(app)
    settings_context = SettingsContext(
        settings_store=settings_store,
        history=history,
        cache=cache,
        updater=updater,
        refresh_idle=idle.refresh,
        clock=clock,
        poster_url=poster_url,
        engine=engine,
        catalog=catalog,
        runner=runner,
        token_store=settings.token_store,
        pin=pin_service,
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
        poster_store=poster_store,
        image_client=image_client,
        presence=presence,
    )
    _register_routes_and_pin(app, context, pin_service, settings_store)
    return app
