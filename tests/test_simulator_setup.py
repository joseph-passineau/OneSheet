"""Tests for the simulator's setup mode, made-up keys and network buttons."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from setup_api_helpers import open_pairing
from simulator_helpers import run_simulator

from onesheet.tmdb import BAD_KEY_MESSAGE
from onesheet.web import setup_routes

HTTP_OK = 200
HTTP_NO_CONTENT = 204
HTTP_NOT_FOUND = 404
HTTP_UNAUTHORIZED = 401
HTTP_UNPROCESSABLE = 422
LOOPBACK_CLIENT = ("127.0.0.1", 50000)
DATA_PREFIX = "data: "
PAIRING_DIGITS = 6
EXPECTED_PLAYERS = 3
MADE_UP_KEY = "made-up-key"
MADE_UP_SPACED_KEY = "  made-up banana  "
SETUP_PLAYERS = {
    "Basement projector": True,
    "Kitchen speaker": False,
    "Living room TV": True,
}


def test_setup_flag_starts_with_nothing_configured_and_three_made_up_players(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    code, _output, app = run_simulator(monkeypatch, ["--setup"])
    settings = app.state.settings_store.settings
    players = app.state.engine.players.all()

    assert code == 0
    assert settings.setup.done is False
    assert app.state.token_store.token is None
    assert settings.players.followed is None
    assert len(players) == EXPECTED_PLAYERS
    assert {player.name for player in players} == set(SETUP_PLAYERS)
    assert any(player.cast_type == "audio" for player in players)
    with TestClient(app) as client:
        open_pairing(client, app)
        setup = client.get("/api/setup").json()
        listed = client.get("/api/players").json()
    assert setup["done"] is False
    assert setup["has_key"] is False
    assert setup["key_from_environment"] is False
    assert setup["players"] is None
    assert {player["name"]: player["followed"] for player in listed} == SETUP_PLAYERS


def test_setup_flag_asks_for_the_number_like_the_real_display(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    code, _output, app = run_simulator(monkeypatch, ["--setup"])
    with TestClient(app, client=LOOPBACK_CLIENT) as client:
        with client.stream("GET", "/events/display") as response:
            line = next(line for line in response.iter_lines() if line.startswith(DATA_PREFIX))
        view = json.loads(line[len(DATA_PREFIX) :])
        code_text = view["notice"]["lines"][-1]["code"]
        number = code_text.replace(" ", "")
        refused = client.get("/api/settings")
        opened = client.post("/api/pairing/open", json={"number": number})
        allowed = client.get("/api/settings")
    assert code == 0
    assert view["notice"]["heading"] == "Set up your display"
    assert len(number) == PAIRING_DIGITS and number.isdigit()
    assert refused.status_code == HTTP_UNAUTHORIZED
    assert refused.json()["reason"] == "pairing"
    assert opened.status_code == HTTP_NO_CONTENT
    assert allowed.status_code == HTTP_OK


def test_without_setup_flag_setup_is_already_done(monkeypatch: pytest.MonkeyPatch) -> None:
    code, _output, app = run_simulator(monkeypatch, [])

    assert code == 0
    assert app.state.settings_store.settings.setup.done is True


def test_made_up_keys_are_accepted_without_network_and_other_keys_are_refused(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    code, _output, app = run_simulator(monkeypatch, ["--setup"])

    def refuse_to_ask(_token: str) -> str | None:
        raise AssertionError("the simulator must not ask TMDB about a key")

    monkeypatch.setattr(setup_routes, "check_token", refuse_to_ask)
    with caplog.at_level(logging.DEBUG), TestClient(app) as client:
        open_pairing(client, app)
        refused = client.put("/api/key", json={"key": "real-looking-key"})
        bare = client.put("/api/key", json={"key": "made-up"})
        accepted = client.put("/api/key", json={"key": f"  {MADE_UP_KEY}\n"})
        spaced = client.put("/api/key", json={"key": MADE_UP_SPACED_KEY})
        setup = client.get("/api/setup").json()
        done = client.post("/api/setup/done")
        finished = client.get("/api/setup").json()

    assert code == 0
    assert refused.status_code == HTTP_UNPROCESSABLE
    assert refused.json()["detail"] == BAD_KEY_MESSAGE
    assert bare.status_code == HTTP_UNPROCESSABLE
    assert bare.json()["detail"] == BAD_KEY_MESSAGE
    assert accepted.status_code == HTTP_NO_CONTENT
    assert spaced.status_code == HTTP_NO_CONTENT
    assert app.state.token_store.token == MADE_UP_SPACED_KEY.strip()
    assert setup["has_key"] is True
    assert done.status_code == HTTP_NO_CONTENT
    assert finished["done"] is True
    for text in (refused.text, bare.text, accepted.text, spaced.text, caplog.text):
        assert MADE_UP_KEY not in text
        assert MADE_UP_SPACED_KEY.strip() not in text
        assert "real-looking-key" not in text


def test_simulator_never_reads_or_writes_the_token_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    home = tmp_path / "home"
    folder = home / ".onesheet"
    folder.mkdir(parents=True)
    token_path = folder / "tmdb-token"
    monkeypatch.setattr(Path, "home", classmethod(lambda _cls: home))

    code, _output, app = run_simulator(monkeypatch, ["--setup"])
    assert code == 0
    assert app.state.token_store.token is None
    with TestClient(app) as client:
        open_pairing(client, app)
        assert client.get("/api/setup").json()["has_key"] is False
        saved = client.put("/api/key", json={"key": "made-up-in-memory"})
    assert saved.status_code == HTTP_NO_CONTENT
    assert app.state.token_store.token == "made-up-in-memory"
    assert not token_path.exists()

    token_path.write_text("from-the-file", encoding="utf-8")
    second_code, _second_output, second_app = run_simulator(monkeypatch, ["--setup"])
    assert second_code == 0
    assert second_app.state.token_store.token is None
    with TestClient(second_app) as client:
        open_pairing(client, second_app)
        assert client.get("/api/setup").json()["has_key"] is False
        second_saved = client.put("/api/key", json={"key": "made-up-again"})
    assert second_saved.status_code == HTTP_NO_CONTENT
    assert token_path.read_text(encoding="utf-8") == "from-the-file"


def test_scenario_page_has_network_buttons_and_they_toggle_the_address(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    code, _output, app = run_simulator(monkeypatch, ["--setup"])
    with TestClient(app) as client:
        page = client.get("/simulator").text
        initial = app.state.address_tracker.address
        lost = client.post("/simulator/network", json={"online": False})
        after_lost = app.state.address_tracker.address
        code_lost = client.get("/code.svg").status_code
        back = client.post("/simulator/network", json={"online": True})
        after_back = app.state.address_tracker.address
        code_back = client.get("/code.svg").status_code

    assert code == 0
    assert "Network lost" in page
    assert "Network back" in page
    assert 'data-network="false"' in page
    assert 'data-network="true"' in page
    assert initial == "127.0.0.1"
    assert lost.status_code == HTTP_NO_CONTENT
    assert after_lost is None
    assert code_lost == HTTP_NOT_FOUND
    assert back.status_code == HTTP_NO_CONTENT
    assert after_back == initial
    assert code_back == HTTP_OK
