"""Tests for the simulator page, start route and copied posters."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient
from runner_helpers import FakeClock
from web_helpers import fake_poster_url

from onesheet.engine import Engine
from onesheet.simulator.catalog import SimulatorCatalog
from onesheet.simulator.routes import add_simulator_routes
from onesheet.simulator.scenarios import SCENARIOS
from onesheet.web.address import AddressTracker
from onesheet.web.app import create_app
from onesheet.web.app_options import WebOptions

HTTP_OK = 200
HTTP_NOT_FOUND = 404
HTTP_NO_CONTENT = 204


class FakeSource:
    def __init__(self) -> None:
        self.played: list[str] = []

    def play_scenario(self, scenario_id: str) -> None:
        self.played.append(scenario_id)


def make_app() -> tuple[FastAPI, FakeSource]:
    tracker = AddressTracker(finder=lambda: "192.0.2.10")
    app = create_app(
        Engine(),
        SimulatorCatalog(),
        FakeClock(),
        fake_poster_url,
        WebOptions(port=8080, address_tracker=tracker),
    )
    source = FakeSource()
    add_simulator_routes(app, source)
    return app, source


def test_simulator_page_has_one_button_per_scenario_and_links() -> None:
    app, _source = make_app()
    with TestClient(app) as client:
        page = client.get("/simulator")
    assert page.status_code == HTTP_OK
    for scenario in SCENARIOS:
        assert scenario.label in page.text
        assert f'data-scenario="{scenario.id}"' in page.text
    assert 'href="/display"' in page.text
    assert 'href="/"' in page.text


def test_start_route_plays_a_scenario_and_refuses_unknown_ones() -> None:
    app, source = make_app()
    with TestClient(app) as client:
        started = client.post("/simulator/start", json={"scenario": "film-from-start"})
        unknown = client.post("/simulator/start", json={"scenario": "missing"})
    assert started.status_code == HTTP_NO_CONTENT
    assert source.played == ["film-from-start"]
    assert unknown.status_code == HTTP_NOT_FOUND


def test_mockup_posters_are_copied_and_served() -> None:
    app, _source = make_app()
    with TestClient(app) as client:
        poster = client.get("/simulator/posters/last-lighthouse.svg")
        missing = client.get("/simulator/posters/missing.svg")
    assert poster.status_code == HTTP_OK
    assert poster.headers["content-type"].startswith("image/svg")
    assert "<svg" in poster.text
    assert missing.status_code == HTTP_NOT_FOUND
