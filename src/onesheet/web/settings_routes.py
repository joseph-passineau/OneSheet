"""Routes for settings and history, and their views."""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from http import HTTPStatus
from typing import Literal

from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel, Field

from onesheet.engine import Engine, EngineState
from onesheet.history import History
from onesheet.idle import IdleLists, idle_posters
from onesheet.idle_updater import IdleUpdater
from onesheet.play_counter import Play, PlayCounter
from onesheet.runner import Clock, Runner
from onesheet.settings import IdleKind, IdleSettings, RatingLimit, SettingsStore
from onesheet.title_cache import TitleCache
from onesheet.titles import TitleKind
from onesheet.web.settings_view import (
    HistoryView,
    HistoryViewSource,
    SettingsView,
    build_history_view,
    build_settings_view,
)
from onesheet.web.view_parts import PosterUrl

CANNOT_UNDO_MESSAGE = "This can no longer be undone."
MAX_TMDB_ID = 2_147_483_647

_LOGGER = logging.getLogger(__name__)


class IdleService:
    """Connect the idle updater, history hook and engine's idle posters."""

    def __init__(
        self,
        engine: Engine,
        history: History,
        settings_store: SettingsStore,
        clock: Clock,
    ) -> None:
        self.engine = engine
        self.history = history
        self.settings_store = settings_store
        self.clock = clock
        self.play_counter: PlayCounter | None = None
        self.runner: Runner | None = None
        self.updater: IdleUpdater | None = None
        self._applied_date: date | None = None
        self._pending_plays: list[Play] = []

    def apply(self, lists: IdleLists) -> None:
        now = self.clock()
        idle_settings = self.settings_store.settings.idle
        posters = idle_posters(idle_settings, self.history.titles(), lists, now)
        self.engine.set_idle(posters, idle_settings)
        self._applied_date = now.date()
        if self.runner is not None:
            self.runner.notify_change()

    def refresh(self) -> None:
        if self.updater is None:
            return
        try:
            self.apply(self.updater.current_lists())
        except sqlite3.OperationalError as error:
            _LOGGER.warning("Could not refresh idle posters from the database: %s", error)

    def _save_pending_plays(self) -> bool:
        while self._pending_plays:
            play = self._pending_plays[0]
            try:
                self.history.save(play)
            except sqlite3.OperationalError as error:
                _LOGGER.warning("Could not save a play; will try again later: %s", error)
                return False
            _LOGGER.info("Saved play %r", play)
            self._pending_plays.pop(0)
        return True

    def on_state(self, state: EngineState, now: datetime) -> None:
        if self.updater is not None and self._applied_date != now.date():
            self.refresh()
        if self.play_counter is None:
            return
        play = self.play_counter.update(state.choice, now, player_name=state.player_name)
        if play is not None:
            self._pending_plays.append(play)
        if not self._pending_plays or not self._save_pending_plays():
            return
        self.refresh()
        if self.updater is not None:
            self.updater.notify_change()


class IdleSettingsRequest(IdleSettings):
    kinds: tuple[IdleKind, ...] = Field(...)
    rating_limit: RatingLimit = Field(...)
    time_per_poster_seconds: Literal[30, 60, 300, 900] = Field(...)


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
    language: str


def _history_changed(context: SettingsContext) -> None:
    context.refresh_idle()
    context.updater.notify_change()


def register_settings_routes(app: FastAPI, context: SettingsContext) -> None:
    """Register the settings and history API routes."""
    app.state.settings_store = context.settings_store
    app.state.history = context.history

    @app.get("/api/settings")
    async def api_settings() -> SettingsView:
        settings = context.settings_store.settings
        return build_settings_view(settings, context.history.titles())

    @app.put("/api/settings/idle", status_code=HTTPStatus.NO_CONTENT)
    async def api_put_idle(body: IdleSettingsRequest) -> Response:
        idle = IdleSettings.model_validate(body.model_dump())
        context.settings_store.save_idle(idle)
        _LOGGER.info("Settings changed: idle=%r", idle)
        context.refresh_idle()
        context.updater.notify_change()
        return Response(status_code=HTTPStatus.NO_CONTENT)

    @app.get("/api/history")
    async def api_history() -> HistoryView:
        settings = context.settings_store.settings
        source = HistoryViewSource(
            settings=settings,
            cache=context.cache,
            now=context.clock(),
            poster_url=context.poster_url,
            language=context.language,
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
