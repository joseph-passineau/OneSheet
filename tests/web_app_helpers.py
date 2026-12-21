"""Helpers for building the web application in the service API tests."""

from __future__ import annotations

import socket
from datetime import timedelta
from pathlib import Path
from random import Random

from fastapi import FastAPI
from history_helpers import START, make_play
from idle_helpers import make_title
from runner_helpers import FakeClock
from web_helpers import FakeCatalog, fixed_clock, make_tracker, poster_url

from onesheet.database import open_database
from onesheet.display_content import Timing
from onesheet.engine import Engine
from onesheet.history import History
from onesheet.runner import Clock
from onesheet.settings import SettingsStore, SetupSettings
from onesheet.title_cache import TitleCache
from onesheet.titles import Title
from onesheet.web.app import create_app
from onesheet.web.app_options import WebOptions

PORT = 8080


def mark_setup_done(app: FastAPI) -> None:
    """Mark the first setup done in an already built application."""
    app.state.settings_store.save_setup(SetupSettings(done=True))
    app.state.idle_service.apply(app.state.updater.current_lists())


def setup_done_database(folder: Path) -> Path:
    """Create a database in a folder with the first setup done and return its path."""
    path = folder / "onesheet.db"
    connection = open_database(path)
    try:
        SettingsStore(connection).save_setup(SetupSettings(done=True))
    finally:
        connection.close()
    return path


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def seed_cached_history(tmp_path: Path) -> Title:
    """Write one cached, allowed history title to the test database."""
    path = tmp_path / "onesheet.db"
    connection = open_database(path)
    title = make_title(10, "The Last Lighthouse", certification="PG", poster="/lighthouse.jpg")
    poster_folder = tmp_path / "posters"
    poster_folder.mkdir()
    (poster_folder / "lighthouse.jpg").write_bytes(b"lighthouse")
    TitleCache(connection).save_title(title, "en-CA", START)
    History(connection).save(make_play("play", tmdb_id=10, last_shown_at=START))
    connection.close()
    return title


def make_idle_display_app(tmp_path: Path, title: Title) -> tuple[FastAPI, Engine]:
    timing = Timing(first_minute=timedelta(0))
    clock = FakeClock(START)
    engine = Engine(timing=timing, random_source=Random(1))
    app = make_service_app(
        tmp_path,
        engine=engine,
        catalog=FakeCatalog(title=title),
        clock=clock,
        timing=timing,
    )
    return app, engine


def make_service_app(
    tmp_path: Path,
    *,
    engine: Engine | None = None,
    catalog: FakeCatalog | None = None,
    clock: Clock | None = None,
    timing: Timing | None = None,
) -> FastAPI:
    chosen_timing = Timing() if timing is None else timing
    chosen_engine = (
        Engine(timing=chosen_timing, random_source=Random(1)) if engine is None else engine
    )
    chosen_catalog = FakeCatalog() if catalog is None else catalog
    chosen_clock: Clock = fixed_clock() if clock is None else clock
    tracker, _finder = make_tracker()
    database_path = tmp_path / "onesheet.db"
    connection = open_database(database_path)
    try:
        SettingsStore(connection).save_setup(SetupSettings(done=True))
    finally:
        connection.close()
    return create_app(
        chosen_engine,
        chosen_catalog,
        chosen_clock,
        poster_url,
        WebOptions(
            port=PORT,
            address_tracker=tracker,
            database_path=database_path,
            timing=chosen_timing,
        ),
    )
