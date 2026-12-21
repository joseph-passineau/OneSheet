"""Web routes: pages, live events, search and pick."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from functools import partial
from http import HTTPStatus
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field, StrictStr

from onesheet.background import run_in_daemon
from onesheet.engine import Engine
from onesheet.matching import merge_same_title
from onesheet.players import UNKNOWN_PLAYER_NAME, Player, follows_player
from onesheet.poster_store import PosterStore, download_poster, poster_filename
from onesheet.runner import Clock, Runner
from onesheet.settings import PlayersSettings
from onesheet.titles import TitleKind
from onesheet.tmdb import Catalog
from onesheet.tmdb_parsing import CatalogError
from onesheet.web.address import AddressTracker, qr_svg
from onesheet.web.companion_view import (
    CompanionOption,
    option_list,
)
from onesheet.web.health_routes import register_health_route
from onesheet.web.settings_routes import SettingsContext, register_settings_routes
from onesheet.web.setup_routes import CompanionPresence, SetupConfig, register_setup_routes
from onesheet.web.view_parts import PosterUrl

TEMPLATES_FOLDER = Path(__file__).parent / "templates"
CONTENT_EVENT = "content"
MAX_SEARCH_RESULTS = 20
TMDB_ERROR_MESSAGE = "TMDB could not be reached. Try again."
HTTP_PORT = 80
POSTER_MEDIA_TYPES = {".jpg": "image/jpeg", ".png": "image/png"}

_LOGGER = logging.getLogger(__name__)


class PickRequest(BaseModel):
    kind: TitleKind
    tmdb_id: int


class PlayersRequest(PlayersSettings):
    followed: tuple[StrictStr, ...] | None = Field(...)


class PlayerView(BaseModel):
    id: str
    name: str
    cast_type: str | None
    connected: bool
    followed: bool


@dataclass
class Context:
    engine: Engine
    catalog: Catalog
    clock: Clock
    runner: Runner
    tracker: AddressTracker
    templates: Jinja2Templates
    poster_url: PosterUrl
    port: int
    package_version: str
    settings: SettingsContext
    poster_store: PosterStore
    image_client: httpx.Client
    presence: CompanionPresence
    check_key: Callable[[str], str | None] | None = None


def companion_address(tracker: AddressTracker, port: int) -> str | None:
    """Return host or host:port, leaving out port 80."""
    host = tracker.address
    if host is None:
        return None
    if port == HTTP_PORT:
        return host
    return f"{host}:{port}"


def _catalog_error(error: CatalogError) -> HTTPException:
    _LOGGER.warning("TMDB request failed: %s", error)
    return HTTPException(status_code=HTTPStatus.BAD_GATEWAY, detail=TMDB_ERROR_MESSAGE)


async def _content_events(feed: Any) -> AsyncIterator[ServerSentEvent]:
    async for view in feed.listen():
        yield ServerSentEvent(data=view, event=CONTENT_EVENT)


def _register_page_routes(app: FastAPI, context: Context) -> None:
    @app.api_route("/", methods=["GET", "HEAD"], response_class=HTMLResponse)
    def companion_page(request: Request) -> Response:
        return context.templates.TemplateResponse(
            request, "companion.html", {"version": context.package_version}
        )

    @app.api_route("/display", methods=["GET", "HEAD"], response_class=HTMLResponse)
    def display_page(request: Request) -> Response:
        _LOGGER.info("Serving display page for version %s", context.package_version)
        return context.templates.TemplateResponse(
            request, "display.html", {"version": context.package_version}
        )

    @app.get("/code.svg")
    def code_svg() -> Response:
        address = companion_address(context.tracker, context.port)
        if address is None:
            return Response(status_code=HTTPStatus.NOT_FOUND)
        return Response(content=qr_svg(address), media_type="image/svg+xml")


def _register_event_routes(app: FastAPI, context: Context) -> None:
    @app.get("/events/display", response_class=EventSourceResponse)
    async def events_display() -> AsyncIterator[ServerSentEvent]:
        async for event in _content_events(context.runner.display):
            yield event

    @app.get("/events/companion", response_class=EventSourceResponse)
    async def events_companion() -> AsyncIterator[ServerSentEvent]:
        context.presence.opened()
        context.runner.notify_change()
        try:
            async for event in _content_events(context.runner.companion):
                yield event
        finally:
            context.presence.closed()
            context.runner.notify_change()


def _register_search_route(app: FastAPI, context: Context) -> None:
    @app.get("/api/search")
    async def api_search(name: str = "") -> list[CompanionOption]:
        term = name.strip()
        if not term:
            return []
        try:
            candidates = await run_in_daemon(partial(context.catalog.search, term, None))
        except CatalogError as error:
            raise _catalog_error(error) from None
        distinct = merge_same_title(candidates)
        return option_list(distinct[:MAX_SEARCH_RESULTS], context.poster_url)


def _register_pick_routes(app: FastAPI, context: Context) -> None:
    @app.post("/api/pick", status_code=HTTPStatus.NO_CONTENT)
    async def api_pick(body: PickRequest) -> Response:
        try:
            title = await run_in_daemon(partial(context.catalog.details, body.kind, body.tmdb_id))
        except CatalogError as error:
            raise _catalog_error(error) from None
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

    @app.post("/api/light-up", status_code=HTTPStatus.NO_CONTENT)
    async def api_light_up() -> Response:
        context.engine.light_up()
        context.runner.notify_change()
        return Response(status_code=HTTPStatus.NO_CONTENT)


def _player_view(
    player: Player,
    followed: tuple[str, ...] | None,
    saved_names: dict[str, str],
) -> PlayerView:
    name = player.name or saved_names.get(player.id) or UNKNOWN_PLAYER_NAME
    return PlayerView(
        id=player.id,
        name=name,
        cast_type=player.cast_type,
        connected=player.connected,
        followed=follows_player(player.id, followed, player.cast_type),
    )


def _unseen_followed_players(
    known: set[str],
    followed: tuple[str, ...] | None,
    saved_names: dict[str, str],
) -> list[PlayerView]:
    if followed is None:
        return []
    return [
        PlayerView(
            id=identifier,
            name=saved_names.get(identifier) or UNKNOWN_PLAYER_NAME,
            cast_type=None,
            connected=False,
            followed=True,
        )
        for identifier in followed
        if identifier not in known
    ]


def _register_player_routes(app: FastAPI, context: Context) -> None:
    @app.get("/api/players")
    async def api_players() -> list[PlayerView]:
        settings = context.settings.settings_store.settings
        followed = settings.players.followed
        saved_names = settings.players.names
        known = context.engine.players.all()
        views = [_player_view(player, followed, saved_names) for player in known]
        views.extend(
            _unseen_followed_players({player.id for player in known}, followed, saved_names)
        )
        return sorted(views, key=lambda view: (view.name.casefold(), view.id))

    @app.put("/api/settings/players", status_code=HTTPStatus.NO_CONTENT)
    async def api_put_players(body: PlayersRequest) -> Response:
        previous = context.settings.settings_store.settings.players
        names = dict(previous.names)
        for player in context.engine.players.all():
            if player.name:
                names[player.id] = player.name
        context.settings.settings_store.save_players(
            PlayersSettings(followed=body.followed, names=names)
        )
        _LOGGER.info("Settings changed: players=%r", body.followed)
        context.settings.refresh_idle()
        return Response(status_code=HTTPStatus.NO_CONTENT)


def _poster_response(path: str, content: bytes) -> Response:
    media_type = POSTER_MEDIA_TYPES.get(Path(path).suffix.lower(), "image/jpeg")
    return Response(content=content, media_type=media_type)


def _register_poster_route(app: FastAPI, context: Context) -> None:
    @app.get("/posters/{name}")
    async def poster_image(name: str) -> Response:
        path = f"/{name}"
        if poster_filename(path) is None:
            raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
        if context.poster_store.has(path):
            content = await context.poster_store.file(path)
            if content is not None:
                return _poster_response(path, content)
        try:
            content = await run_in_daemon(partial(download_poster, context.image_client, path))
        except CatalogError as error:
            _LOGGER.warning("TMDB image request failed: %s", error)
            raise HTTPException(
                status_code=HTTPStatus.BAD_GATEWAY, detail=TMDB_ERROR_MESSAGE
            ) from None
        try:
            await context.poster_store.save(path, content)
        except OSError as error:
            _LOGGER.warning("Could not save poster %s: %s", path, error)
        else:
            context.settings.refresh_idle()
        return _poster_response(path, content)


def register_routes(app: FastAPI, context: Context) -> None:
    """Register every page, event and API route."""
    _register_page_routes(app, context)
    register_health_route(app, context.package_version, context.runner)
    _register_event_routes(app, context)
    _register_search_route(app, context)
    _register_pick_routes(app, context)
    _register_player_routes(app, context)
    _register_poster_route(app, context)
    register_settings_routes(app, context.settings)
    register_setup_routes(app, SetupConfig(context.settings, context.presence, context.check_key))
