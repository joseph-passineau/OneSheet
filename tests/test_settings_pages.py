"""Tests for the new settings menu wording and access values."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from web_app_helpers import make_service_app
from web_helpers import FakeCatalog

from onesheet.cast.entries import Entry, Kind
from onesheet.database import open_database
from onesheet.engine import Engine
from onesheet.settings import SettingsStore, SetupSettings
from onesheet.token_store import TOKEN_ENV, TokenStore
from onesheet.web.app import create_app
from onesheet.web.app_options import WebOptions

HTTP_NO_CONTENT = 204
HTTP_OK = 200
MADE_UP_ENV_KEY = "made-up-environment-key"


def _pages(client: TestClient) -> dict[str, dict[str, str]]:
    body = client.get("/api/settings").json()
    return {page["page"]: page for page in body["pages"]}


def _fixed_clock() -> datetime:
    return datetime(2026, 12, 20, 19, 30, tzinfo=UTC)


def _see_player(app: FastAPI, identifier: str, name: str, cast_type: str) -> None:
    entry = Entry(
        time=_fixed_clock(),
        kind=Kind.PLAYER,
        player=identifier,
        data={"name": name, "cast_type": cast_type},
    )
    app.state.engine.handle(entry)


def test_screen_menu_line_words_each_direction(tmp_path: Path) -> None:
    with TestClient(make_service_app(tmp_path)) as client:
        lines = {}
        for rotation in ("none", "right", "left", "half"):
            client.put("/api/settings/screen", json={"rotation": rotation})
            lines[rotation] = _pages(client)["screen"]["line"]
    assert lines == {
        "none": "Image not turned",
        "right": "Image turned right",
        "left": "Image turned left",
        "half": "Image upside down",
    }


def test_players_menu_line_counts_followed_players_and_handles_none(tmp_path: Path) -> None:
    app = make_service_app(tmp_path)
    with TestClient(app) as client:
        assert _pages(client)["players"]["line"] == "No player found yet"
        _see_player(app, "one", "Living room TV", "cast")
        _see_player(app, "two", "Bedroom TV", "cast")
        _see_player(app, "three", "Kitchen speaker", "audio")
        line = _pages(client)["players"]["line"]
        client.put("/api/settings/players", json={"followed": ["one"]})
        chosen = _pages(client)["players"]["line"]
    assert line == "Following 2 of 3"
    assert chosen == "Following 1 of 3"


def test_access_menu_line_changes_with_language_and_pin(tmp_path: Path) -> None:
    with TestClient(make_service_app(tmp_path)) as client:
        assert _pages(client)["access"] == {
            "page": "access",
            "title": "Language, PIN and TMDB key",
            "line": "English (Canada) \u00b7 no PIN",
        }
        client.put("/api/settings/language", json={"posters": "fr-CA"})
        french = _pages(client)["access"]["line"]
        client.put("/api/pin", json={"pin": "7391"})
        opened = client.post("/api/pin/open", json={"pin": "7391"})
        assert opened.status_code == HTTP_NO_CONTENT
        pinned = _pages(client)["access"]["line"]
        body = client.get("/api/settings").text
    assert french == "Fran\u00e7ais (Canada) \u00b7 no PIN"
    assert pinned == "Fran\u00e7ais (Canada) \u00b7 PIN on"
    assert "7391" not in body


def test_access_values_report_a_key_from_the_environment_without_showing_it(
    tmp_path: Path,
) -> None:
    folder = tmp_path / ".onesheet"
    connection = open_database(folder / "onesheet.db")
    try:
        SettingsStore(connection).save_setup(SetupSettings(done=True))
    finally:
        connection.close()
    store = TokenStore(folder, {TOKEN_ENV: MADE_UP_ENV_KEY})
    app = create_app(
        Engine(),
        FakeCatalog(),
        _fixed_clock,
        options=WebOptions(
            port=8080,
            database_path=folder / "onesheet.db",
            token_store=store,
        ),
    )
    with TestClient(app) as client:
        response = client.get("/api/settings")
    assert response.status_code == HTTP_OK
    assert response.json()["values"]["access"] == {
        "has_pin": False,
        "has_key": True,
        "key_from_environment": True,
    }
    assert MADE_UP_ENV_KEY not in response.text


def test_third_party_fields_do_not_appear_in_the_template_as_a_theme_line(
    tmp_path: Path,
) -> None:
    template = (
        Path(__file__).resolve().parent.parent
        / "src"
        / "onesheet"
        / "web"
        / "templates"
        / "companion.html"
    ).read_text(encoding="utf-8")
    for text in (
        "Language, PIN and TMDB key",
        "New PIN, 4 to 6 digits",
        "This key comes from the computer's environment.",
        "Enter the PIN",
    ):
        assert text in template
    assert "settings-theme" not in template
