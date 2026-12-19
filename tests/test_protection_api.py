"""Tests for the playing and protection settings API, light up and menu lines."""

from __future__ import annotations

import json
import logging
from datetime import timedelta
from pathlib import Path
from random import Random
from typing import Any

import pytest
from fastapi.testclient import TestClient
from history_helpers import START
from idle_helpers import make_title
from runner_helpers import FakeClock
from web_app_helpers import make_service_app
from web_helpers import FakeCatalog

from onesheet.database import open_database
from onesheet.display_content import DisplayState, Timing
from onesheet.engine import Engine
from onesheet.settings import ProtectionSettings, SettingsStore
from onesheet.titles import Title

HTTP_OK = 200
HTTP_NO_CONTENT = 204
HTTP_FORBIDDEN = 403
HTTP_UNPROCESSABLE = 422
PORT = 8080
NIGHT = START + timedelta(hours=4)

DEFAULT_PLAYING = {
    "other_posters": True,
    "minutes_per_poster": 10,
}
DEFAULT_PROTECTION = {
    "shift": True,
    "dim": "playing",
    "dark_after_minutes": 120,
    "night": True,
    "night_from": "23:00",
    "night_to": "07:00",
}


def _pages(body: Any) -> dict[str, dict[str, str]]:
    return {page["page"]: page for page in body["pages"]}


def test_put_playing_and_protection_save_and_change_menu_lines(tmp_path: Path) -> None:
    with TestClient(make_service_app(tmp_path)) as client:
        playing = client.put(
            "/api/settings/playing",
            json={"other_posters": False, "minutes_per_poster": 30},
        )
        one = client.get("/api/settings").json()
        changed = client.put(
            "/api/settings/playing",
            json={"other_posters": True, "minutes_per_poster": 5},
        )
        five = client.get("/api/settings").json()
        protection = client.put(
            "/api/settings/protection",
            json={
                "shift": False,
                "dim": "always",
                "dark_after_minutes": 30,
                "night": False,
                "night_from": "22:30",
                "night_to": "06:15",
            },
        )
        protected = client.get("/api/settings").json()
        never = client.put(
            "/api/settings/protection",
            json={**DEFAULT_PROTECTION, "dark_after_minutes": None, "night": False},
        )
        no_dark = client.get("/api/settings").json()
        hours = client.put(
            "/api/settings/protection",
            json={**DEFAULT_PROTECTION, "night": False, "dark_after_minutes": 120},
        )
        two_hours = client.get("/api/settings").json()

    assert playing.status_code == HTTP_NO_CONTENT
    assert changed.status_code == HTTP_NO_CONTENT
    assert _pages(one)["playing"]["line"] == "One poster per title"
    assert five["values"]["playing"] == {"other_posters": True, "minutes_per_poster": 5}
    assert _pages(five)["playing"]["line"] == "Change posters every 5 minutes"
    assert protection.status_code == HTTP_NO_CONTENT
    assert protected["values"]["protection"] == {
        "shift": False,
        "dim": "always",
        "dark_after_minutes": 30,
        "night": False,
        "night_from": "22:30",
        "night_to": "06:15",
    }
    assert _pages(protected)["protection"]["line"] == (
        "Image shift off \u00b7 dark after 30 minutes"
    )
    assert never.status_code == HTTP_NO_CONTENT
    assert _pages(no_dark)["protection"]["line"] == ("Image shift on \u00b7 never dark")
    assert hours.status_code == HTTP_NO_CONTENT
    assert _pages(two_hours)["protection"]["line"] == ("Image shift on \u00b7 dark after 2 hours")


def test_protection_menu_line_shows_custom_night_hours(tmp_path: Path) -> None:
    with TestClient(make_service_app(tmp_path)) as client:
        response = client.put(
            "/api/settings/protection",
            json={**DEFAULT_PROTECTION, "night_from": "22:30", "night_to": "06:15"},
        )
        body = client.get("/api/settings").json()
    assert response.status_code == HTTP_NO_CONTENT
    assert _pages(body)["protection"]["line"] == (
        "Image shift on \u00b7 dark from 10:30 PM to 6:15 AM"
    )


@pytest.mark.parametrize(
    ("page", "payload"),
    [
        ("playing", {"other_posters": True}),
        ("playing", {"minutes_per_poster": 10}),
        ("playing", {"other_posters": "yes", "minutes_per_poster": 10}),
        ("playing", {"other_posters": True, "minutes_per_poster": 15}),
        ("protection", {key: value for key, value in DEFAULT_PROTECTION.items() if key != "dim"}),
        ("protection", {**DEFAULT_PROTECTION, "dim": "sometimes"}),
        ("protection", {**DEFAULT_PROTECTION, "dark_after_minutes": 60}),
        ("protection", {**DEFAULT_PROTECTION, "shift": 1}),
        ("protection", {**DEFAULT_PROTECTION, "night_from": "23:00", "night_to": "23:00"}),
        ("protection", {**DEFAULT_PROTECTION, "night_from": "25:00"}),
        ("protection", {**DEFAULT_PROTECTION, "night_to": "07:00:30"}),
        ("protection", {**DEFAULT_PROTECTION, "night_from": "23:00Z"}),
        ("protection", {**DEFAULT_PROTECTION, "night_from": "23:00+02:00"}),
        ("protection", {**DEFAULT_PROTECTION, "night_from": 3600}),
    ],
)
def test_put_playing_and_protection_refuse_bad_or_missing_values(
    tmp_path: Path, page: str, payload: dict[str, object]
) -> None:
    with TestClient(make_service_app(tmp_path)) as client:
        response = client.put(f"/api/settings/{page}", json=payload)
        body = client.get("/api/settings").json()
    assert response.status_code == HTTP_UNPROCESSABLE
    assert body["values"]["playing"] == DEFAULT_PLAYING
    assert body["values"]["protection"] == DEFAULT_PROTECTION


def test_put_protection_applies_shift_and_dimming_without_a_restart(tmp_path: Path) -> None:
    engine = Engine(timing=Timing(first_minute=timedelta(0)), random_source=Random(1))
    clock = FakeClock(START)
    app = make_service_app(tmp_path, engine=engine, clock=clock)
    with TestClient(app) as client:
        before = engine.state(START).content
        response = client.put(
            "/api/settings/protection",
            json={
                **DEFAULT_PROTECTION,
                "shift": False,
                "dim": "always",
                "night": False,
                "dark_after_minutes": None,
            },
        )
        after = engine.state(START).content
    assert before.shift is True
    assert before.dimmed is False
    assert response.status_code == HTTP_NO_CONTENT
    assert after.shift is False
    assert after.dimmed is True


def _setup_title() -> Title:
    return make_title(
        10,
        "The Last Lighthouse",
        poster="/one.jpg",
        other_poster_paths=("/two.jpg",),
    )


def test_put_playing_applies_without_a_restart(tmp_path: Path) -> None:
    title = _setup_title()
    engine = Engine(
        timing=Timing(first_minute=timedelta(0), minute=timedelta(seconds=1)),
        random_source=Random(1),
    )
    clock = FakeClock(START)
    app = make_service_app(tmp_path, engine=engine, catalog=FakeCatalog(title=title), clock=clock)
    with TestClient(app) as client:
        client.post("/api/pick", json={"kind": "movie", "tmdb_id": 10})
        before = engine.state(START).content
        response = client.put(
            "/api/settings/playing",
            json={"other_posters": True, "minutes_per_poster": 5},
        )
        after = engine.state(START + timedelta(seconds=1)).content
        for offset in range(2, 6):
            after = engine.state(START + timedelta(seconds=offset)).content
    assert before.poster is not None and before.poster.path == "/one.jpg"
    assert response.status_code == HTTP_NO_CONTENT
    after_poster = after.poster
    assert after_poster is not None
    assert after_poster.path == "/two.jpg"


def test_light_up_lights_a_dark_screen_and_returns_no_content(tmp_path: Path) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    SettingsStore(connection).save_protection(ProtectionSettings(night=True))
    connection.close()
    clock = FakeClock(NIGHT)
    timing = Timing(first_minute=timedelta(0))
    engine = Engine(timing=timing, random_source=Random(1))
    app = make_service_app(tmp_path, engine=engine, clock=clock, timing=timing)
    with TestClient(app) as client:
        dark = engine.state(clock.now)
        response = client.post("/api/light-up")
        lit = engine.state(clock.now + timedelta(seconds=1))
    assert dark.content.state is DisplayState.DARK
    assert response.status_code == HTTP_NO_CONTENT
    assert lit.content.state is not DisplayState.DARK


def test_cross_site_changes_are_refused_for_the_new_routes(tmp_path: Path) -> None:
    evil = {"Origin": "http://evil.example"}
    with TestClient(make_service_app(tmp_path)) as client:
        playing = client.put(
            "/api/settings/playing",
            json=DEFAULT_PLAYING,
            headers=evil,
        )
        protection = client.put(
            "/api/settings/protection",
            json=DEFAULT_PROTECTION,
            headers=evil,
        )
        light = client.post("/api/light-up", headers=evil)
    assert playing.status_code == HTTP_FORBIDDEN
    assert protection.status_code == HTTP_FORBIDDEN
    assert light.status_code == HTTP_FORBIDDEN


def test_light_up_wakes_the_runner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app = make_service_app(tmp_path)

    async def idle_updater_stays_quiet() -> None:
        return

    monkeypatch.setattr(app.state.updater, "run", idle_updater_stays_quiet)
    calls: list[int] = []
    with TestClient(app) as client:
        runner = app.state.runner
        monkeypatch.setattr(runner, "notify_change", lambda: calls.append(1))
        response = client.post("/api/light-up")
    assert response.status_code == HTTP_NO_CONTENT
    assert calls == [1]


@pytest.mark.parametrize(
    "night_from",
    ["23:00Z", "23:00+02:00", 3600],
)
def test_a_saved_protection_page_with_a_zone_or_number_time_gives_defaults_and_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, night_from: object
) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    try:
        value = (
            '{"shift": false, "dim": "always", "dark_after_minutes": 30, '
            f'"night": true, "night_from": {json.dumps(night_from)}, "night_to": "07:00"}}'
        )
        connection.execute(
            "INSERT INTO settings (page, value) VALUES (?, ?)", ("protection", value)
        )
        with caplog.at_level(logging.WARNING):
            loaded = SettingsStore(connection).settings
    finally:
        connection.close()

    assert loaded.protection == ProtectionSettings()
    assert "protection settings could not be read" in caplog.text
