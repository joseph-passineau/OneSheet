"""Tests that a settings change applies while the TMDB updater is busy."""

from __future__ import annotations

import threading
import time
from datetime import date, timedelta
from pathlib import Path
from random import Random

from fastapi.testclient import TestClient
from history_helpers import START
from runner_helpers import FakeClock
from web_app_helpers import make_service_app, seed_cached_history
from web_helpers import FakeCatalog

from onesheet.display_content import DisplayState, Timing
from onesheet.engine import Engine
from onesheet.titles import Candidate, Title

HTTP_NO_CONTENT = 204
FIVE_SECONDS = 5.0
ONE_SECOND = 1.0


class BlockingCatalog(FakeCatalog):
    def __init__(self, title: Title) -> None:
        super().__init__(title=title)
        self.started = threading.Event()
        self.release = threading.Event()

    def released_between(self, first: date, last: date) -> list[Candidate]:
        self.started.set()
        self.release.wait(FIVE_SECONDS)
        return []


def test_put_idle_applies_within_one_second_while_updater_waits_for_tmdb(
    tmp_path: Path,
) -> None:
    title = seed_cached_history(tmp_path)
    catalog = BlockingCatalog(title)
    clock = FakeClock(START)
    timing = Timing(first_minute=timedelta(0))
    engine = Engine(timing=timing, random_source=Random(1))
    app = make_service_app(
        tmp_path,
        engine=engine,
        catalog=catalog,
        clock=clock,
        timing=timing,
    )
    with TestClient(app) as client:
        try:
            assert catalog.started.wait(FIVE_SECONDS)
            before = engine.state(START).content
            assert before.poster is not None
            started = time.monotonic()
            response = client.put(
                "/api/settings/idle",
                json={
                    "kinds": [],
                    "rating_limit": "G",
                    "time_per_poster_seconds": 60,
                },
            )
            after = engine.state(START).content
            elapsed = time.monotonic() - started
            assert response.status_code == HTTP_NO_CONTENT
            assert elapsed < ONE_SECOND
            assert after.state is DisplayState.DARK
        finally:
            catalog.release.set()
