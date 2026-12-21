"""Tests for recalculating idle posters when the clock date changes."""

from __future__ import annotations

import time
from datetime import date, timedelta
from pathlib import Path
from random import Random

import httpx
from fastapi.testclient import TestClient
from history_helpers import START
from idle_helpers import make_title
from runner_helpers import FakeClock
from web_helpers import FakeCatalog, make_tracker, poster_url

from onesheet.database import open_database
from onesheet.display_content import DisplayState, Timing
from onesheet.engine import Engine
from onesheet.settings import (
    IdleKind,
    IdleSettings,
    ProtectionSettings,
    SettingsStore,
    SetupSettings,
)
from onesheet.title_cache import TitleCache
from onesheet.titles import Title
from onesheet.web.app import create_app
from onesheet.web.app_options import WebOptions

JUST_RELEASED = IdleKind.JUST_RELEASED
RELEASE_DATE = date(2026, 12, 21)
AFTER_MIDNIGHT = START + timedelta(hours=5)
WAIT_SECONDS = 3.0
POLL_SECONDS = 0.05


def _seed(tmp_path: Path, film: Title) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    try:
        cache = TitleCache(connection)
        cache.save_title(film, "en-CA", START)
        cache.save_list("coming-soon", [101], START)
        cache.save_list("just-released", [], START)
        store = SettingsStore(connection)
        store.save_idle(IdleSettings(kinds=(JUST_RELEASED,)))
        store.save_protection(ProtectionSettings(night=False, dark_after_minutes=None))
        store.save_setup(SetupSettings(done=True))
    finally:
        connection.close()
    poster_folder = tmp_path / "posters"
    poster_folder.mkdir()
    (poster_folder / "release.jpg").write_bytes(b"release")


def test_midnight_shows_release_day_poster_without_a_tmdb_request(tmp_path: Path) -> None:
    film = make_title(101, "Release Day", release=RELEASE_DATE, poster="/release.jpg")
    _seed(tmp_path, film)
    clock = FakeClock(START)
    timing = Timing(first_minute=timedelta(0))
    engine = Engine(timing=timing, random_source=Random(1))
    catalog = FakeCatalog(title=film)
    images = httpx.Client(
        transport=httpx.MockTransport(
            lambda _request: httpx.Response(
                200, headers={"content-type": "image/jpeg"}, content=b"release"
            )
        )
    )
    tracker, _finder = make_tracker()
    app = create_app(
        engine,
        catalog,
        clock,
        poster_url,
        WebOptions(
            port=8080,
            address_tracker=tracker,
            database_path=tmp_path / "onesheet.db",
            timing=timing,
            image_client=images,
        ),
    )
    with TestClient(app):
        before = engine.state(clock.now).content
        assert before.state is not DisplayState.IDLE
        clock.now = AFTER_MIDNIGHT
        deadline = time.monotonic() + WAIT_SECONDS
        after = engine.state(clock.now).content
        while after.poster is None and time.monotonic() < deadline:
            time.sleep(POLL_SECONDS)
            after = engine.state(clock.now).content
    assert after.state is DisplayState.IDLE
    assert after.poster is not None
    assert after.poster.title == "Release Day"
    assert catalog.list_calls == []
    assert catalog.details_calls == []
