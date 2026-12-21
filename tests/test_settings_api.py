"""Tests for the settings API and its menu wording."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from history_helpers import START, make_play
from web_app_helpers import make_idle_display_app, make_service_app, seed_cached_history

from onesheet.display_content import DisplayState
from onesheet.history import History

HTTP_OK = 200
HTTP_NO_CONTENT = 204
HTTP_FORBIDDEN = 403
HTTP_UNPROCESSABLE = 422
IDLE_DEFAULT_LINE = "Previously shown, coming soon \u00b7 up to PG"


def _pages(body: Any) -> dict[str, Any]:
    return {page["page"]: page for page in body["pages"]}


def test_get_settings_returns_menu_lines_and_idle_values(tmp_path: Path) -> None:
    with TestClient(make_service_app(tmp_path)) as client:
        response = client.get("/api/settings")

    assert response.status_code == HTTP_OK
    body = response.json()
    pages = _pages(body)
    assert [page["page"] for page in body["pages"]] == [
        "playing",
        "idle",
        "history",
        "protection",
        "screen",
        "players",
        "access",
        "updates",
        "diagnostics",
        "about",
    ]
    assert pages["playing"]["title"] == "When something is playing"
    assert pages["playing"]["line"] == "Change posters every 10 minutes"
    assert pages["idle"]["title"] == "When nothing is playing"
    assert pages["idle"]["line"] == IDLE_DEFAULT_LINE
    assert pages["history"]["line"] == "Nothing yet"
    assert pages["protection"]["title"] == "Burn-in protection"
    assert pages["protection"]["line"] == "Image shift on \u00b7 dark from 11 PM to 7 AM"
    assert pages["screen"]["title"] == "Screen"
    assert pages["screen"]["line"] == "Image not turned"
    assert pages["players"]["line"] == "No player found yet"
    assert pages["access"]["title"] == "Language, PIN and TMDB key"
    assert pages["access"]["line"] == "English (Canada) \u00b7 no PIN"
    assert pages["diagnostics"]["title"] == "Diagnostics"
    assert pages["diagnostics"]["line"] == "Raw player data and reports"
    assert pages["about"]["line"] == "Version and credits"
    assert body["values"]["access"] == {
        "has_pin": False,
        "has_key": False,
        "key_from_environment": False,
    }
    assert body["values"]["screen"] == {"rotation": "none"}
    assert body["values"]["players"] == {"followed": None}
    assert body["values"]["idle"] == {
        "kinds": ["previously-shown", "coming-soon"],
        "rating_limit": "PG",
        "time_per_poster_seconds": 60,
    }
    assert body["values"]["playing"] == {
        "other_posters": True,
        "minutes_per_poster": 10,
    }
    assert body["values"]["protection"] == {
        "shift": True,
        "dim": "playing",
        "dark_after_minutes": 120,
        "night": True,
        "night_from": "23:00",
        "night_to": "07:00",
    }


def test_put_idle_saves_the_page_and_changes_the_menu_line(tmp_path: Path) -> None:
    app = make_service_app(tmp_path)
    with TestClient(app) as client:
        saved = client.put(
            "/api/settings/idle",
            json={
                "kinds": ["just-released"],
                "rating_limit": "R",
                "time_per_poster_seconds": 300,
            },
        )
        first = client.get("/api/settings").json()
        dark = client.put(
            "/api/settings/idle",
            json={"kinds": [], "rating_limit": "R", "time_per_poster_seconds": 300},
        )
        second = client.get("/api/settings").json()

    assert saved.status_code == HTTP_NO_CONTENT
    assert dark.status_code == HTTP_NO_CONTENT
    assert _pages(first)["idle"]["line"] == "Just released \u00b7 up to R"
    assert first["values"]["idle"] == {
        "kinds": ["just-released"],
        "rating_limit": "R",
        "time_per_poster_seconds": 300,
    }
    assert _pages(second)["idle"]["line"] == "Screen stays dark"


def test_put_idle_accepts_any_rating_in_the_menu_line(tmp_path: Path) -> None:
    with TestClient(make_service_app(tmp_path)) as client:
        response = client.put(
            "/api/settings/idle",
            json={
                "kinds": ["previously-shown", "just-released"],
                "rating_limit": "any",
                "time_per_poster_seconds": 900,
            },
        )
        body = client.get("/api/settings").json()

    assert response.status_code == HTTP_NO_CONTENT
    assert _pages(body)["idle"]["line"] == ("Previously shown, just released \u00b7 any rating")


@pytest.mark.parametrize(
    "page",
    [
        {"kinds": ["other"], "rating_limit": "PG", "time_per_poster_seconds": 60},
        {
            "kinds": ["coming-soon", "coming-soon"],
            "rating_limit": "PG",
            "time_per_poster_seconds": 60,
        },
        {"kinds": ["coming-soon"], "rating_limit": "NC-17", "time_per_poster_seconds": 60},
        {"kinds": ["coming-soon"], "rating_limit": "PG", "time_per_poster_seconds": 120},
    ],
)
def test_put_idle_refuses_values_outside_the_table(tmp_path: Path, page: dict[str, object]) -> None:
    with TestClient(make_service_app(tmp_path)) as client:
        response = client.put("/api/settings/idle", json=page)
        unchanged = client.get("/api/settings").json()

    assert response.status_code == HTTP_UNPROCESSABLE
    assert _pages(unchanged)["idle"]["line"] == IDLE_DEFAULT_LINE


@pytest.mark.parametrize(
    "missing",
    [
        ("kinds", "rating_limit", "time_per_poster_seconds"),
        ("rating_limit", "time_per_poster_seconds"),
        ("kinds", "time_per_poster_seconds"),
        ("kinds", "rating_limit"),
    ],
)
def test_put_idle_refuses_missing_fields(tmp_path: Path, missing: tuple[str, ...]) -> None:
    page: dict[str, object] = {
        "kinds": ["just-released"],
        "rating_limit": "R",
        "time_per_poster_seconds": 300,
    }
    for field in missing:
        page.pop(field)
    with TestClient(make_service_app(tmp_path)) as client:
        saved = client.put(
            "/api/settings/idle",
            json={
                "kinds": ["previously-shown"],
                "rating_limit": "G",
                "time_per_poster_seconds": 60,
            },
        )
        response = client.put("/api/settings/idle", json=page)
        body = client.get("/api/settings").json()
    assert saved.status_code == HTTP_NO_CONTENT
    assert response.status_code == HTTP_UNPROCESSABLE
    assert body["values"]["idle"] == {
        "kinds": ["previously-shown"],
        "rating_limit": "G",
        "time_per_poster_seconds": 60,
    }


@pytest.mark.parametrize("route", ["/api/history/remove", "/api/history/restore"])
@pytest.mark.parametrize("tmdb_id", [0, -1, 2_147_483_648])
def test_history_routes_refuse_impossible_tmdb_ids(
    tmp_path: Path, route: str, tmdb_id: int
) -> None:
    with TestClient(make_service_app(tmp_path)) as client:
        response = client.post(route, json={"kind": "movie", "tmdb_id": tmdb_id})
    assert response.status_code == HTTP_UNPROCESSABLE


def test_history_menu_line_counts_one_or_more_titles(tmp_path: Path) -> None:
    app = make_service_app(tmp_path)
    with TestClient(app) as client:
        app_history: History = app.state.history
        app_history.save(make_play("one", tmdb_id=10))
        one = client.get("/api/settings").json()
        app_history.save(make_play("two", tmdb_id=11))
        many = client.get("/api/settings").json()
        app_history.clear(app.state.clock())
        none = client.get("/api/settings").json()

    assert _pages(one)["history"]["line"] == "1 title"
    assert _pages(many)["history"]["line"] == "2 titles"
    assert _pages(none)["history"]["line"] == "Nothing yet"


def test_put_idle_changes_the_display_without_a_restart(tmp_path: Path) -> None:
    title = seed_cached_history(tmp_path)
    app, engine = make_idle_display_app(tmp_path, title)
    with TestClient(app) as client:
        before = engine.state(START).content
        response = client.put(
            "/api/settings/idle",
            json={
                "kinds": ["previously-shown"],
                "rating_limit": "G",
                "time_per_poster_seconds": 60,
            },
        )
        after = engine.state(START).content

    assert before.state is DisplayState.IDLE
    assert before.poster is not None
    assert before.poster.title == "The Last Lighthouse"
    assert response.status_code == HTTP_NO_CONTENT
    assert after.state is DisplayState.NOTICE
    assert after.poster is None


def test_cross_site_changes_are_refused_for_each_new_change_route(
    tmp_path: Path,
) -> None:
    evil = {"Origin": "http://evil.example"}
    with TestClient(make_service_app(tmp_path)) as client:
        settings = client.put(
            "/api/settings/idle",
            json={
                "kinds": ["coming-soon"],
                "rating_limit": "PG",
                "time_per_poster_seconds": 60,
            },
            headers=evil,
        )
        remove = client.post(
            "/api/history/remove",
            json={"kind": "movie", "tmdb_id": 10},
            headers=evil,
        )
        restore = client.post(
            "/api/history/restore",
            json={"kind": "movie", "tmdb_id": 10},
            headers=evil,
        )
        clear = client.post("/api/history/clear", headers=evil)
        same_origin = client.put(
            "/api/settings/idle",
            json={
                "kinds": ["coming-soon"],
                "rating_limit": "PG",
                "time_per_poster_seconds": 60,
            },
            headers={"Host": "testserver", "Origin": "http://testserver"},
        )
    assert settings.status_code == HTTP_FORBIDDEN
    assert remove.status_code == HTTP_FORBIDDEN
    assert restore.status_code == HTTP_FORBIDDEN
    assert clear.status_code == HTTP_FORBIDDEN
    assert same_origin.status_code == HTTP_NO_CONTENT


def test_settings_saved_on_one_app_are_still_there_on_the_same_file(
    tmp_path: Path,
) -> None:
    with TestClient(make_service_app(tmp_path)) as client:
        saved = client.put(
            "/api/settings/idle",
            json={
                "kinds": ["coming-soon"],
                "rating_limit": "PG-13",
                "time_per_poster_seconds": 30,
            },
        )
        assert saved.status_code == HTTP_NO_CONTENT
    with TestClient(make_service_app(tmp_path)) as client:
        body = client.get("/api/settings").json()
    assert body["values"]["idle"] == {
        "kinds": ["coming-soon"],
        "rating_limit": "PG-13",
        "time_per_poster_seconds": 30,
    }
