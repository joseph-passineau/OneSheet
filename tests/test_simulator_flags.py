"""Tests for the simulator's command line flags and memory database."""

from __future__ import annotations

import io
import time
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from web_app_helpers import free_port
from web_helpers import FakeCatalog

from onesheet.display_content import Timing
from onesheet.match_command import TOKEN_ENV
from onesheet.settings import IdleKind
from onesheet.simulator import command as simulator_command
from onesheet.simulator import offline as simulator_offline
from onesheet.simulator.routes import add_simulator_routes

FAST_TIMING = Timing(
    first_minute=timedelta(seconds=5),
    play_minimum=timedelta(seconds=10),
    absence_limit=timedelta(seconds=30),
    minute=timedelta(seconds=1),
)
HTTP_OK = 200
EXPECTED_LISTS = 2
WAIT_SECONDS = 5.0


class ReturningServer:
    exit_code = 0

    def run(self) -> None:
        pass


class FakeSource:
    def play_scenario(self, _scenario_id: str) -> None:
        pass


def _run_simulator(
    monkeypatch: pytest.MonkeyPatch,
    argv: list[str],
    env: dict[str, str] | None = None,
) -> tuple[int, str, Any]:
    captured: list[Any] = []

    def create_server(app: Any, _host: str, _port: int) -> ReturningServer:
        captured.append(app)
        return ReturningServer()

    monkeypatch.setattr(simulator_command, "create_server", create_server)
    output = io.StringIO()
    code = simulator_command.main(
        ["--port", str(free_port()), *argv],
        env={} if env is None else env,
        stdout=output,
    )
    return code, output.getvalue(), captured[-1]


def test_simulator_starts_with_seed_data_and_normal_timing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    code, output, app = _run_simulator(monkeypatch, [])

    assert code == 0
    assert "Simulator: http://127.0.0.1:" in output
    assert app.state.timing == Timing(
        first_minute=timedelta(seconds=60),
        play_minimum=timedelta(seconds=600),
        absence_limit=timedelta(seconds=1800),
    )
    assert app.state.history.titles()
    cache = app.state.cache
    assert cache.get_list(IdleKind.COMING_SOON.value, app.state.clock()) is not None
    assert cache.get_list(IdleKind.JUST_RELEASED.value, app.state.clock()) is not None


def test_simulator_fast_shortens_the_timings_and_says_so(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    code, _output, app = _run_simulator(monkeypatch, ["--fast"])

    assert code == 0
    assert app.state.timing == FAST_TIMING
    with TestClient(app) as client:
        page = client.get("/simulator").text
    assert "Fast timing is on" in page


def test_simulator_scenario_page_mentions_fast_only_when_on() -> None:
    app = FastAPI()
    add_simulator_routes(app, FakeSource())
    with TestClient(app) as client:
        normal = client.get("/simulator").text
    fast_app = FastAPI()
    add_simulator_routes(fast_app, FakeSource(), fast=True)
    with TestClient(fast_app) as client:
        fast = client.get("/simulator").text
    assert "Fast timing is on" not in normal
    assert "Fast timing is on" in fast


def test_simulator_empty_starts_without_history_or_lists(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    code, _output, app = _run_simulator(monkeypatch, ["--empty"])

    assert code == 0
    assert app.state.history.titles() == []
    cache = app.state.cache
    assert cache.get_list(IdleKind.COMING_SOON.value, app.state.clock()) is None
    assert cache.get_list(IdleKind.JUST_RELEASED.value, app.state.clock()) is None


def test_simulator_real_titles_keeps_the_memory_database_and_leaves_lists(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[object, str]] = []

    def make_catalog(client: object, language: str) -> FakeCatalog:
        calls.append((client, language))
        return FakeCatalog()

    monkeypatch.setattr(simulator_command, "TmdbCatalog", make_catalog)
    code, _output, app = _run_simulator(monkeypatch, ["--real-titles"], {TOKEN_ENV: "fake-token"})

    assert code == 0
    assert len(calls) == 1
    assert calls[0][1] == "en-CA"
    assert app.state.history.titles()
    cache = app.state.cache
    assert cache.get_list(IdleKind.COMING_SOON.value, app.state.clock()) is None
    assert cache.get_list(IdleKind.JUST_RELEASED.value, app.state.clock()) is None
    assert app.state.settings_store.settings.idle.kinds == (
        IdleKind.PREVIOUSLY_SHOWN,
        IdleKind.COMING_SOON,
        IdleKind.JUST_RELEASED,
    )
    with TestClient(app) as client:
        assert client.get("/display").status_code == HTTP_OK
        deadline = time.monotonic() + WAIT_SECONDS
        while len(app.state.catalog.list_calls) < EXPECTED_LISTS:
            assert time.monotonic() < deadline
            time.sleep(0.01)
        calls = app.state.catalog.list_calls
        assert calls[0] == (
            app.state.clock().date() + timedelta(days=1),
            app.state.clock().date() + timedelta(days=90),
        )
        assert calls[1] == (
            app.state.clock().date() - timedelta(days=60),
            app.state.clock().date(),
        )
        assert app.state.cache.get_list(IdleKind.COMING_SOON.value, app.state.clock()) == []
        assert app.state.cache.get_list(IdleKind.JUST_RELEASED.value, app.state.clock()) == []


def test_simulator_real_poster_url_serves_svg_locally_and_jpg_from_tmdb() -> None:
    assert (
        simulator_offline.simulator_real_poster_url("/ink-and-ember.svg", "w185")
        == "/simulator/posters/ink-and-ember.svg"
    )
    assert simulator_offline.simulator_real_poster_url("/abc.jpg", "w185") == (
        "https://image.tmdb.org/t/p/w185/abc.jpg"
    )


def test_simulator_never_opens_a_file_in_the_home_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def refuse(_path: Path) -> None:
        raise AssertionError("the simulator must not open a database file")

    monkeypatch.setattr("onesheet.web.app.open_database", refuse)
    monkeypatch.setattr(Path, "home", classmethod(lambda _cls: tmp_path))
    code, _output, _app = _run_simulator(monkeypatch, [])

    assert code == 0
    assert list(tmp_path.rglob("*.db")) == []
