"""Tests for the whole first setup, from an empty folder to the first idle poster."""

from __future__ import annotations

import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from idle_helpers import make_title
from setup_api_helpers import open_pairing
from web_helpers import make_tracker

from onesheet.display_content import Timing
from onesheet.engine import Engine
from onesheet.titles import Candidate, Title, TitleKind
from onesheet.token_store import TokenStore
from onesheet.web import setup_routes
from onesheet.web.app import create_app
from onesheet.web.app_options import WebOptions

TODAY = datetime(2026, 12, 20, 19, 30, tzinfo=UTC)
MADE_UP_KEY = "made-up-key-for-setup"
HTTP_NO_CONTENT = 204
WAIT_SECONDS = 5.0
POLL_SECONDS = 0.02


class _FlowCatalog:
    def __init__(self, title: Title) -> None:
        self.title = title
        self.candidate = Candidate(
            kind=TitleKind.MOVIE,
            tmdb_id=title.tmdb_id,
            name=title.name,
            original_name=title.name,
            year=title.year,
            poster_path=title.poster_path,
        )

    def search(self, name: str, kind: TitleKind | None) -> list[Candidate]:
        return []

    def details(self, kind: TitleKind, tmdb_id: int) -> Title:
        return self.title

    def released_between(self, first: date, last: date) -> list[Candidate]:
        return [self.candidate]


def _flow_app(tmp_path: Path, catalog: _FlowCatalog) -> tuple[FastAPI, Engine, Path]:
    folder = tmp_path / ".onesheet"
    store = TokenStore(folder, {})
    poster_folder = tmp_path / "posters"
    transport = httpx.MockTransport(
        lambda _request: httpx.Response(
            200,
            headers={"content-type": "image/jpeg"},
            content=b"idle-poster-bytes",
        )
    )
    images = httpx.Client(transport=transport)
    tracker, _finder = make_tracker()
    engine = Engine(timing=Timing(first_minute=timedelta(minutes=1)))
    app = create_app(
        engine,
        catalog,
        lambda: TODAY,
        options=WebOptions(
            port=8080,
            address_tracker=tracker,
            database_path=folder / "onesheet.db",
            poster_folder=poster_folder,
            image_client=images,
            token_store=store,
        ),
    )
    return app, engine, poster_folder


def test_five_steps_from_an_empty_folder_reach_the_first_idle_poster(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(setup_routes, "check_token", lambda _token: None)
    title = make_title(
        101,
        "Idle Film",
        certification="G",
        poster="/idle.jpg",
        release=TODAY.date() - timedelta(days=5),
    )
    app, engine, poster_folder = _flow_app(tmp_path, _FlowCatalog(title))
    with TestClient(app) as client:
        open_pairing(client, app)
        assert client.get("/api/setup").json()["done"] is False

        screen = client.put("/api/settings/screen", json={"rotation": "right"})
        key = client.put("/api/key", json={"key": MADE_UP_KEY})
        language = client.put("/api/settings/language", json={"posters": "fr-CA"})
        rating = client.put(
            "/api/settings/idle",
            json={
                "kinds": ["just-released"],
                "rating_limit": "G",
                "time_per_poster_seconds": 60,
            },
        )
        players = client.put("/api/settings/players", json={"followed": []})
        for response in (screen, key, language, rating, players):
            assert response.status_code == HTTP_NO_CONTENT

        idle_service = app.state.idle_service
        state = engine.state(TODAY)
        idle_service.on_state(state, TODAY)
        assert app.state.play_counter.current_title is None
        assert app.state.history.titles() == []
        time.sleep(0.2)
        assert not poster_folder.exists() or list(poster_folder.iterdir()) == []

        done = client.post("/api/setup/done")
        assert done.status_code == HTTP_NO_CONTENT
        setup = client.get("/api/setup").json()
        assert setup == {
            "done": True,
            "has_key": True,
            "key_from_environment": False,
            "rotation": "right",
            "language": "fr-CA",
            "rating_limit": "G",
            "players": [],
        }

        deadline = time.monotonic() + WAIT_SECONDS
        while not (poster_folder / "idle.jpg").is_file() and time.monotonic() < deadline:
            time.sleep(POLL_SECONDS)
        assert poster_folder.is_dir()
        assert [item.name for item in poster_folder.iterdir()] == ["idle.jpg"]
        assert app.state.poster_store.has("/idle.jpg") is True
        assert app.state.history.titles() == []
