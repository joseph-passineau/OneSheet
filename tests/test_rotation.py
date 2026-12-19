"""Tests for the display rotation setting and view."""

from __future__ import annotations

from pathlib import Path

from display_helpers import NOW, make_playback, matched, movie
from fastapi.testclient import TestClient
from web_app_helpers import make_service_app

from onesheet.display_content import build_content
from onesheet.engine import EngineState
from onesheet.settings import Rotation
from onesheet.web.display_view import build_display_view

HTTP_NO_CONTENT = 204
HTTP_UNPROCESSABLE = 422


def _poster_url(path: str, size: str) -> str:
    return f"https://images.test/{size}{path}"


def test_each_rotation_is_saved_in_the_screen_page_and_returned_in_settings(
    tmp_path: Path,
) -> None:
    with TestClient(make_service_app(tmp_path)) as client:
        for rotation in ("none", "right", "left", "half"):
            saved = client.put("/api/settings/screen", json={"rotation": rotation})
            assert saved.status_code == HTTP_NO_CONTENT
            body = client.get("/api/settings").json()
            assert body["values"]["screen"] == {"rotation": rotation}


def test_put_screen_refuses_other_values(tmp_path: Path) -> None:
    with TestClient(make_service_app(tmp_path)) as client:
        for payload in ({"rotation": "upside-down"}, {"rotation": 90}, {}):
            response = client.put("/api/settings/screen", json=payload)
            assert response.status_code == HTTP_UNPROCESSABLE


def test_rotation_stays_after_a_new_app_reads_the_same_database(tmp_path: Path) -> None:
    with TestClient(make_service_app(tmp_path)) as client:
        client.put("/api/settings/screen", json={"rotation": "left"})
    with TestClient(make_service_app(tmp_path)) as client:
        body = client.get("/api/settings").json()
    assert Rotation(body["values"]["screen"]["rotation"]) is Rotation.LEFT


def test_display_view_carries_the_rotation_including_the_no_network_notice() -> None:
    choice = matched(movie(), make_playback())
    state = EngineState(
        choice=choice,
        content=build_content(choice, NOW),
        player_name="Living room TV",
        reported_name="The Last Lighthouse",
    )
    view = build_display_view(state, _poster_url, "192.0.2.10:8080", Rotation.RIGHT)
    no_network = build_display_view(state, _poster_url, None, Rotation.HALF)
    assert view.rotation is Rotation.RIGHT
    assert no_network.rotation is Rotation.HALF
