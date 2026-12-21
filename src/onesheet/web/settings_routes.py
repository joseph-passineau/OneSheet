"""Routes for settings and history, and their views."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import time
from functools import partial
from http import HTTPStatus
from typing import Literal

from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel, Field, StrictBool

from onesheet.background import run_in_daemon
from onesheet.engine import Engine
from onesheet.history import History
from onesheet.idle_updater import IdleUpdater
from onesheet.live_catalog import LiveCatalog
from onesheet.pin import PinService
from onesheet.runner import Clock, Runner
from onesheet.settings import (
    Dimming,
    IdleKind,
    IdleSettings,
    LanguageSettings,
    PlayingSettings,
    PosterLanguage,
    ProtectionSettings,
    RatingLimit,
    Rotation,
    ScreenSettings,
    SettingsStore,
)
from onesheet.title_cache import TitleCache
from onesheet.titles import TitleKind
from onesheet.tmdb import Catalog
from onesheet.tmdb_parsing import CatalogError
from onesheet.token_store import TokenStore
from onesheet.web.history_view import HistoryView, HistoryViewSource, build_history_view
from onesheet.web.settings_view import (
    SettingsSummary,
    SettingsView,
    build_settings_view,
)
from onesheet.web.view_parts import PosterUrl

CANNOT_UNDO_MESSAGE = "This can no longer be undone."
MAX_TMDB_ID = 2_147_483_647

_LOGGER = logging.getLogger(__name__)


class IdleSettingsRequest(IdleSettings):
    kinds: tuple[IdleKind, ...] = Field(...)
    rating_limit: RatingLimit = Field(...)
    time_per_poster_seconds: Literal[30, 60, 300, 900] = Field(...)


class PlayingSettingsRequest(PlayingSettings):
    other_posters: StrictBool = Field(...)
    minutes_per_poster: Literal[5, 10, 20, 30] = Field(...)


class ProtectionSettingsRequest(ProtectionSettings):
    shift: StrictBool = Field(...)
    dim: Dimming = Field(...)
    dark_after_minutes: Literal[30, 120, 360] | None = Field(...)
    night: StrictBool = Field(...)
    night_from: time = Field(...)
    night_to: time = Field(...)


class LanguageSettingsRequest(LanguageSettings):
    posters: PosterLanguage = Field(...)


class ScreenSettingsRequest(ScreenSettings):
    rotation: Rotation = Field(...)


class HistoryTitleRequest(BaseModel):
    kind: TitleKind
    tmdb_id: int = Field(ge=1, le=MAX_TMDB_ID)


@dataclass(frozen=True)
class SettingsContext:
    settings_store: SettingsStore
    history: History
    cache: TitleCache
    updater: IdleUpdater
    refresh_idle: Callable[[], None]
    clock: Clock
    poster_url: PosterUrl
    engine: Engine
    catalog: Catalog
    runner: Runner
    token_store: TokenStore | None
    pin: PinService
    package_version: str


def _history_changed(context: SettingsContext) -> None:
    context.refresh_idle()
    context.updater.notify_change()


async def _apply_language(context: SettingsContext, language: str) -> None:
    if isinstance(context.catalog, LiveCatalog) and context.token_store is not None:
        context.catalog.use(context.token_store.token, language)
    context.engine.forget_matches()
    context.runner.forget_lookups()
    context.updater.set_language(language)
    pick = context.engine.manual_pick_title()
    if pick is not None:
        try:
            title = await run_in_daemon(partial(context.catalog.details, pick.kind, pick.tmdb_id))
        except CatalogError:
            pass
        else:
            context.engine.replace_pick_title(title)
    context.refresh_idle()
    context.updater.notify_change()
    context.runner.notify_change()


def _register_settings_write_routes(app: FastAPI, context: SettingsContext) -> None:
    @app.put("/api/settings/idle", status_code=HTTPStatus.NO_CONTENT)
    async def api_put_idle(body: IdleSettingsRequest) -> Response:
        idle = IdleSettings.model_validate(body.model_dump())
        context.settings_store.save_idle(idle)
        _LOGGER.info("Settings changed: idle=%r", idle)
        context.refresh_idle()
        context.updater.notify_change()
        return Response(status_code=HTTPStatus.NO_CONTENT)

    @app.put("/api/settings/playing", status_code=HTTPStatus.NO_CONTENT)
    async def api_put_playing(body: PlayingSettingsRequest) -> Response:
        playing = PlayingSettings.model_validate(body.model_dump())
        context.settings_store.save_playing(playing)
        _LOGGER.info("Settings changed: playing=%r", playing)
        context.refresh_idle()
        return Response(status_code=HTTPStatus.NO_CONTENT)

    @app.put("/api/settings/protection", status_code=HTTPStatus.NO_CONTENT)
    async def api_put_protection(body: ProtectionSettingsRequest) -> Response:
        protection = ProtectionSettings.model_validate(body.model_dump())
        context.settings_store.save_protection(protection)
        _LOGGER.info("Settings changed: protection=%r", protection)
        context.refresh_idle()
        return Response(status_code=HTTPStatus.NO_CONTENT)

    @app.put("/api/settings/language", status_code=HTTPStatus.NO_CONTENT)
    async def api_put_language(body: LanguageSettingsRequest) -> Response:
        language = LanguageSettings.model_validate(body.model_dump())
        context.settings_store.save_language(language)
        _LOGGER.info("Settings changed: language=%r", language)
        await _apply_language(context, language.posters.value)
        return Response(status_code=HTTPStatus.NO_CONTENT)

    @app.put("/api/settings/screen", status_code=HTTPStatus.NO_CONTENT)
    async def api_put_screen(body: ScreenSettingsRequest) -> Response:
        screen = ScreenSettings.model_validate(body.model_dump())
        context.settings_store.save_screen(screen)
        _LOGGER.info("Settings changed: screen=%r", screen)
        context.runner.notify_change()
        return Response(status_code=HTTPStatus.NO_CONTENT)


def _register_history_routes(app: FastAPI, context: SettingsContext) -> None:
    @app.get("/api/history")
    async def api_history() -> HistoryView:
        settings = context.settings_store.settings
        source = HistoryViewSource(
            settings=settings,
            cache=context.cache,
            now=context.clock(),
            poster_url=context.poster_url,
            language=settings.language.posters.value,
        )
        return build_history_view(context.history.titles(), source)

    @app.post("/api/history/remove", status_code=HTTPStatus.NO_CONTENT)
    async def api_history_remove(body: HistoryTitleRequest) -> Response:
        context.history.remove(body.kind, body.tmdb_id, context.clock())
        _history_changed(context)
        return Response(status_code=HTTPStatus.NO_CONTENT)

    @app.post("/api/history/restore", status_code=HTTPStatus.NO_CONTENT)
    async def api_history_restore(body: HistoryTitleRequest) -> Response:
        if not context.history.restore(body.kind, body.tmdb_id):
            raise HTTPException(status_code=HTTPStatus.NOT_FOUND, detail=CANNOT_UNDO_MESSAGE)
        _history_changed(context)
        return Response(status_code=HTTPStatus.NO_CONTENT)

    @app.post("/api/history/clear", status_code=HTTPStatus.NO_CONTENT)
    async def api_history_clear() -> Response:
        context.history.clear(context.clock())
        _history_changed(context)
        return Response(status_code=HTTPStatus.NO_CONTENT)


def register_settings_routes(app: FastAPI, context: SettingsContext) -> None:
    """Register the settings and history API routes."""
    app.state.settings_store = context.settings_store
    app.state.history = context.history

    @app.get("/api/settings")
    async def api_settings() -> SettingsView:
        settings = context.settings_store.settings
        token_store = context.token_store
        summary = SettingsSummary(
            players=context.engine.players.all(),
            has_pin=context.pin.is_set(),
            has_key=token_store is not None and token_store.token is not None,
            key_from_environment=bool(token_store is not None and token_store.from_environment),
            version=context.package_version,
        )
        return build_settings_view(settings, context.history.titles(), summary)

    _register_settings_write_routes(app, context)
    _register_history_routes(app, context)
