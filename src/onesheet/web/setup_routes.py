"""First setup: presence of a phone, setup values and the key and finish routes."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import partial
from http import HTTPStatus

from fastapi import FastAPI, HTTPException, Request, Response
from pydantic import BaseModel

from onesheet.background import run_in_daemon
from onesheet.live_catalog import LiveCatalog
from onesheet.log_files import hide_from_logs
from onesheet.runner import Clock
from onesheet.settings import (
    PosterLanguage,
    RatingLimit,
    Rotation,
    SetupSettings,
)
from onesheet.tmdb import (
    BAD_KEY_MESSAGE,
    UNREACHABLE_MESSAGE,
    check_token,
    needs_tmdb_check,
)
from onesheet.token_store import (
    KEY_FROM_ENVIRONMENT_MESSAGE,
    TokenFromEnvironmentError,
    TokenStore,
)
from onesheet.web.settings_routes import SettingsContext

PHONE_GRACE = timedelta(minutes=2)
SETUP_DONE_WITHOUT_KEY = "Add your TMDB key first."
_LOGGER = logging.getLogger(__name__)


class CompanionPresence:
    """Count phones with the companion page open, and for two minutes after."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._open = 0
        self._last_seen: datetime | None = None

    def opened(self) -> None:
        self._open += 1
        self._last_seen = self._clock()

    def closed(self) -> None:
        self._open = max(0, self._open - 1)
        self._last_seen = self._clock()

    def is_present(self, now: datetime | None = None) -> bool:
        if self._open > 0:
            return True
        if self._last_seen is None:
            return False
        current = self._clock() if now is None else now
        return current - self._last_seen < PHONE_GRACE


@dataclass(frozen=True)
class SetupConfig:
    """What the setup routes need from the running service."""

    settings: SettingsContext
    presence: CompanionPresence
    check_key: Callable[[str], str | None] | None = None


class SetupView(BaseModel):
    done: bool
    has_key: bool
    key_from_environment: bool
    rotation: Rotation
    language: PosterLanguage
    rating_limit: RatingLimit
    players: list[str] | None


def _token_store(config: SetupConfig) -> TokenStore | None:
    return config.settings.token_store


def _has_key(store: TokenStore | None) -> bool:
    return store is not None and store.token is not None


def _setup_view(config: SetupConfig) -> SetupView:
    settings_store = config.settings.settings_store
    settings = settings_store.settings
    store = _token_store(config)
    followed = settings.players.followed
    return SetupView(
        done=settings.setup.done,
        has_key=_has_key(store),
        key_from_environment=bool(store is not None and store.from_environment),
        rotation=settings.screen.rotation,
        language=settings.language.posters,
        rating_limit=settings.idle.rating_limit,
        players=list(followed) if followed is not None else None,
    )


async def _read_key(request: Request) -> str:
    try:
        body = await request.json()
    except ValueError:
        raise HTTPException(
            status_code=HTTPStatus.UNPROCESSABLE_ENTITY, detail=BAD_KEY_MESSAGE
        ) from None
    if not isinstance(body, dict):
        raise HTTPException(status_code=HTTPStatus.UNPROCESSABLE_ENTITY, detail=BAD_KEY_MESSAGE)
    key = body.get("key")
    if not isinstance(key, str):
        raise HTTPException(status_code=HTTPStatus.UNPROCESSABLE_ENTITY, detail=BAD_KEY_MESSAGE)
    return key


def _apply_new_key(config: SetupConfig, value: str) -> None:
    settings = config.settings
    current_settings = settings.settings_store.settings
    if isinstance(settings.catalog, LiveCatalog):
        settings.catalog.use(value, current_settings.language.posters.value)
    if not current_settings.setup.done:
        return
    settings.engine.forget_matches()
    settings.runner.forget_lookups()
    settings.refresh_idle()
    settings.updater.notify_change()
    settings.runner.notify_change()


async def _save_key(config: SetupConfig, raw: str) -> None:
    store = _token_store(config)
    if store is None or store.from_environment:
        raise HTTPException(
            status_code=HTTPStatus.CONFLICT,
            detail=KEY_FROM_ENVIRONMENT_MESSAGE,
        )
    value = raw.strip()
    if needs_tmdb_check(value):
        hide_from_logs(value)
    checker = check_token if config.check_key is None else config.check_key
    sentence = await run_in_daemon(partial(checker, raw))
    if sentence == UNREACHABLE_MESSAGE:
        raise HTTPException(status_code=HTTPStatus.BAD_GATEWAY, detail=sentence)
    if sentence is not None:
        raise HTTPException(status_code=HTTPStatus.UNPROCESSABLE_ENTITY, detail=sentence)
    try:
        store.save(value)
    except TokenFromEnvironmentError:
        raise HTTPException(
            status_code=HTTPStatus.CONFLICT,
            detail=KEY_FROM_ENVIRONMENT_MESSAGE,
        ) from None
    except OSError:
        raise HTTPException(
            status_code=HTTPStatus.INTERNAL_SERVER_ERROR,
            detail="Could not save the TMDB key.",
        ) from None
    _apply_new_key(config, value)
    _LOGGER.info("TMDB key saved")


def _register_setup_value_routes(app: FastAPI, config: SetupConfig) -> None:
    @app.get("/api/setup")
    async def api_setup() -> SetupView:
        return _setup_view(config)

    @app.put("/api/key", status_code=HTTPStatus.NO_CONTENT)
    async def api_put_key(request: Request) -> Response:
        await _save_key(config, await _read_key(request))
        return Response(status_code=HTTPStatus.NO_CONTENT)


def _register_setup_done_route(app: FastAPI, config: SetupConfig) -> None:
    @app.post("/api/setup/done", status_code=HTTPStatus.NO_CONTENT)
    async def api_setup_done() -> Response:
        settings = config.settings
        store = _token_store(config)
        current = settings.settings_store.settings
        if not current.setup.done and not _has_key(store):
            raise HTTPException(
                status_code=HTTPStatus.CONFLICT,
                detail=SETUP_DONE_WITHOUT_KEY,
            )
        if not current.setup.done:
            settings.settings_store.save_setup(SetupSettings(done=True))
            settings.engine.restart_first_minute(settings.clock())
            settings.refresh_idle()
            settings.updater.notify_change()
            settings.runner.notify_change()
            _LOGGER.info("Setup finished")
        return Response(status_code=HTTPStatus.NO_CONTENT)


def register_setup_routes(app: FastAPI, config: SetupConfig) -> None:
    """Register the first setup API routes."""
    app.state.presence = config.presence
    _register_setup_value_routes(app, config)
    _register_setup_done_route(app, config)
