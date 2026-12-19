"""Tests for the players list and saving the players to follow."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from web_app_helpers import make_service_app

from onesheet.cast.entries import Entry, Kind
from onesheet.settings import PlayersSettings

HTTP_OK = 200
HTTP_NO_CONTENT = 204
HTTP_UNPROCESSABLE = 422
FIRST = "00000000-0000-0000-0000-000000000001"
SECOND = "00000000-0000-0000-0000-000000000002"
SPEAKER = "00000000-0000-0000-0000-000000000003"
T0 = "2026-12-20T19:30:00+00:00"


def _see_player(app: FastAPI, identifier: str, name: str, cast_type: str) -> None:
    at = datetime.fromisoformat(T0)
    entry = Entry(
        time=at,
        kind=Kind.PLAYER,
        player=identifier,
        data={"name": name, "cast_type": cast_type},
    )
    app.state.engine.handle(entry)


def test_get_players_lists_every_known_player_sorted_by_name_with_followed(
    tmp_path: Path,
) -> None:
    app = make_service_app(tmp_path)
    _see_player(app, SECOND, "Bedroom TV", "cast")
    _see_player(app, FIRST, "Living room TV", "cast")
    _see_player(app, SPEAKER, "Kitchen speaker", "audio")
    with TestClient(app) as client:
        response = client.get("/api/players")
    assert response.status_code == HTTP_OK
    players = response.json()
    assert [player["name"] for player in players] == [
        "Bedroom TV",
        "Kitchen speaker",
        "Living room TV",
    ]
    by_name = {player["name"]: player for player in players}
    assert by_name["Bedroom TV"] == {
        "id": SECOND,
        "name": "Bedroom TV",
        "cast_type": "cast",
        "connected": True,
        "followed": True,
    }
    assert by_name["Kitchen speaker"]["followed"] is False


def test_put_players_saves_the_whole_list_and_applies_without_a_restart(
    tmp_path: Path,
) -> None:
    app = make_service_app(tmp_path)
    _see_player(app, FIRST, "Living room TV", "cast")
    _see_player(app, SPEAKER, "Kitchen speaker", "audio")
    with TestClient(app) as client:
        changed = client.put("/api/settings/players", json={"followed": [SPEAKER]})
        after = client.get("/api/players").json()
        settings = client.get("/api/settings").json()
    assert changed.status_code == HTTP_NO_CONTENT
    assert settings["values"]["players"] == {"followed": [SPEAKER]}
    assert {player["name"]: player["followed"] for player in after} == {
        "Kitchen speaker": True,
        "Living room TV": False,
    }


def test_a_followed_player_not_seen_since_the_start_keeps_its_saved_name(
    tmp_path: Path,
) -> None:
    app = make_service_app(tmp_path)
    _see_player(app, FIRST, "Living room TV", "cast")
    with TestClient(app) as client:
        assert (
            client.put("/api/settings/players", json={"followed": [FIRST]}).status_code
            == HTTP_NO_CONTENT
        )
    with TestClient(make_service_app(tmp_path)) as client:
        players = client.get("/api/players").json()
    assert players == [
        {
            "id": FIRST,
            "name": "Living room TV",
            "cast_type": None,
            "connected": False,
            "followed": True,
        }
    ]


def test_saving_players_while_off_keeps_earlier_saved_names(tmp_path: Path) -> None:
    first = make_service_app(tmp_path)
    _see_player(first, FIRST, "Living room TV", "cast")
    with TestClient(first) as client:
        assert (
            client.put("/api/settings/players", json={"followed": [FIRST]}).status_code
            == HTTP_NO_CONTENT
        )
    second = make_service_app(tmp_path)
    with TestClient(second) as client:
        assert (
            client.put("/api/settings/players", json={"followed": [FIRST]}).status_code
            == HTTP_NO_CONTENT
        )
    with TestClient(make_service_app(tmp_path)) as client:
        players = client.get("/api/players").json()
    assert players[0]["name"] == "Living room TV"


def test_put_players_refuses_repeats_too_many_and_wrong_types(tmp_path: Path) -> None:
    with TestClient(make_service_app(tmp_path)) as client:
        repeated = client.put("/api/settings/players", json={"followed": [FIRST, FIRST]})
        too_many = client.put(
            "/api/settings/players",
            json={"followed": [f"player-{index}" for index in range(101)]},
        )
        wrong = client.put("/api/settings/players", json={"followed": "one"})
        missing = client.put("/api/settings/players", json={})
    for response in (repeated, too_many, wrong, missing):
        assert response.status_code == HTTP_UNPROCESSABLE


def test_players_page_is_saved_in_the_database(tmp_path: Path) -> None:
    app = make_service_app(tmp_path)
    with TestClient(app) as client:
        client.put("/api/settings/players", json={"followed": [FIRST]})
        players = app.state.settings_store.settings.players
    assert players.followed == (FIRST,)
    assert players.names == {}


def test_default_followed_still_uses_the_speaker_rule(tmp_path: Path) -> None:
    app = make_service_app(tmp_path)
    _see_player(app, SPEAKER, "Kitchen speaker", "audio")
    with TestClient(app) as client:
        assert client.get("/api/settings").json()["values"]["players"] == {"followed": None}
        assert client.get("/api/players").json()[0]["followed"] is False
    assert PlayersSettings().followed is None
