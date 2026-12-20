"""The web service: build the application around the engine and catalog."""

from __future__ import annotations

import logging
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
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
from onesheet.settings import SettingsStore
from onesheet.title_cache import TitleCache
from onesheet.tmdb import Catalog, create_image_client
from onesheet.tmdb import poster_url as tmdb_poster_url
from onesheet.token_store import TokenStore
from onesheet.update_files import start_updater_service
from onesheet.update_network import DEFAULT_RELEASE_URL, DEFAULT_RELEASES_API_URL
from onesheet.version import package_version
from onesheet.web.address import AddressTracker
from onesheet.web.diagnostics_routes import diagnostics_folder, register_diagnostics_routes
from onesheet.web.idle_service import IdleService
from onesheet.web.lifespan import lifespan
from onesheet.web.origin import register_origin_middleware
from onesheet.web.pin_routes import register_pin_routes
from onesheet.web.routes import (
    HTTP_PORT,
    TEMPLATES_FOLDER,
    Context,
    register_routes,
)
from onesheet.web.settings_routes import SettingsContext
from onesheet.web.setup_routes import CompanionPresence
from onesheet.web.update_routes import UpdateRoutesContext, register_update_routes
from onesheet.web.view_builder import ViewParts, make_view_builder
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
    check_key: Callable[[str], str | None] | None = None
    package_version: str | None = None
    updates_installed: bool | None = None
    update_client: httpx.Client | None = None
    release_url: str = DEFAULT_RELEASE_URL
    releases_api_url: str = DEFAULT_RELEASES_API_URL
    start_update: Callable[[], None] | None = None


def service_poster_url(path: str, _size: str) -> str:
    """Serve display posters from this service's poster folder."""
    return f"/posters{path}" if path.startswith("/") else f"/posters/{path}"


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
    update_context: UpdateRoutesContext,
) -> None:
    register_routes(app, context)
    register_update_routes(app, update_context)
    register_pin_routes(app, pin, settings_store)
    register_diagnostics_routes(app, context)


def _update_routes_context(settings: WebOptions, app_version: str) -> UpdateRoutesContext:
    home = settings.database_path.parent.parent if settings.database_path is not None else None
    current = home / ".local" / "share" / "onesheet" / "current" if home is not None else None
    installed = (
        settings.updates_installed
        if settings.updates_installed is not None
        else current is not None and (current.exists() or current.is_symlink())
    )
    return UpdateRoutesContext(
        package_version=app_version,
        installed=installed,
        home=home,
        client=settings.update_client,
        start_update=settings.start_update or start_updater_service,
        release_url=settings.release_url,
        releases_api_url=settings.releases_api_url,
    )


def _resolve_options(options: WebOptions | None) -> tuple[WebOptions, str]:
    settings = WebOptions() if options is None else options
    app_version = (
        package_version() if settings.package_version is None else settings.package_version
    )
    return settings, app_version


def create_app(
    engine: Engine,
    catalog: ServiceCatalog,
    clock: Clock,
    poster_url: PosterUrl = tmdb_poster_url,
    options: WebOptions | None = None,
) -> FastAPI:
    """Build the application around the engine, catalog and clock."""
    settings, app_version = _resolve_options(options)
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
            view_builder=make_view_builder(
                ViewParts(
                    display_poster_url=display_poster_url,
                    companion_poster_url=poster_url,
                    tracker=tracker,
                    port=settings.port,
                    settings_store=settings_store,
                    presence=presence,
                    version=app_version,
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
        package_version=app_version,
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
        package_version=app_version,
        settings=settings_context,
        poster_store=poster_store,
        image_client=image_client,
        presence=presence,
        check_key=settings.check_key,
    )
    _register_routes_and_pin(
        app,
        context,
        pin_service,
        settings_store,
        _update_routes_context(settings, app_version),
    )
    return app
