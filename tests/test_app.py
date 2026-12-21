"""Tests for the web service endpoints and rules."""

from __future__ import annotations

import logging
from datetime import timedelta
from pathlib import Path

import pytest
from engine_helpers import NIGHT_EXPRESS, T0
from fastapi.testclient import TestClient
from web_app_helpers import make_service_app
from web_helpers import FakeCatalog, fixed_clock, make_tracker, poster_url

from onesheet.engine import Engine
from onesheet.now_playing import ManualPick
from onesheet.titles import Candidate, TitleKind
from onesheet.tmdb_parsing import CatalogError
from onesheet.web.address import qr_svg
from onesheet.web.app import create_app
from onesheet.web.app_options import WebOptions
from onesheet.web.routes import companion_address

HTTP_OK = 200
HTTP_NO_CONTENT = 204
HTTP_NOT_FOUND = 404
HTTP_NOT_MODIFIED = 304
HTTP_UNPROCESSABLE = 422
HTTP_FORBIDDEN = 403
HTTP_BAD_GATEWAY = 502
SEARCH_LIMIT = 20
PORT = 8080
TMDB_MESSAGE = "TMDB could not be reached. Try again."


def test_pages_docs_off_and_events_routes_exist() -> None:
    catalog = FakeCatalog()
    tracker, _finder = make_tracker()
    app = create_app(
        Engine(), catalog, fixed_clock(), poster_url, WebOptions(port=PORT, address_tracker=tracker)
    )
    with TestClient(app) as client:
        companion = client.get("/")
        display = client.get("/display")
        assert companion.status_code == HTTP_OK
        assert "text/html" in companion.headers["content-type"]
        assert display.status_code == HTTP_OK
        assert "text/html" in display.headers["content-type"]
        assert client.get("/docs").status_code == HTTP_NOT_FOUND
        assert client.get("/redoc").status_code == HTTP_NOT_FOUND
        assert client.get("/openapi.json").status_code == HTTP_NOT_FOUND


def test_pages_and_static_files_must_be_revalidated_with_their_etag(tmp_path: Path) -> None:
    app = make_service_app(tmp_path)
    with TestClient(app) as client:
        for path in ("/", "/display", "/static/display.js", "/static/companion.css"):
            response = client.get(path)
            assert response.status_code == HTTP_OK
            assert response.headers["cache-control"] == "no-cache"
        first = client.get("/static/display.js")
        second = client.get("/static/display.js", headers={"If-None-Match": first.headers["etag"]})
        assert second.status_code == HTTP_NOT_MODIFIED
        assert second.headers["cache-control"] == "no-cache"


def test_serving_the_display_page_is_logged_for_the_update_test(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    app = make_service_app(tmp_path)
    with caplog.at_level(logging.INFO), TestClient(app) as client:
        assert client.get("/display").status_code == HTTP_OK
    assert "Serving display page for version" in caplog.text


def test_code_svg_follows_the_address_and_port() -> None:
    tracker, finder = make_tracker()
    catalog = FakeCatalog()
    app = create_app(
        Engine(), catalog, fixed_clock(), poster_url, WebOptions(port=PORT, address_tracker=tracker)
    )
    with TestClient(app) as client:
        response = client.get("/code.svg")
        assert response.status_code == HTTP_OK
        assert response.headers["content-type"].startswith("image/svg+xml")
        assert response.text == qr_svg("192.0.2.10:8080")
        finder.address = "192.0.2.20"
        tracker.refresh()
        assert client.get("/code.svg").text == qr_svg("192.0.2.20:8080")

    finder.address = None
    tracker.refresh()
    app_without = create_app(
        Engine(), catalog, fixed_clock(), poster_url, WebOptions(port=PORT, address_tracker=tracker)
    )
    with TestClient(app_without) as client:
        assert client.get("/code.svg").status_code == HTTP_NOT_FOUND


def test_closing_the_companion_events_marks_the_phone_gone(tmp_path: Path) -> None:
    app = make_service_app(tmp_path)
    presence = app.state.presence
    with TestClient(app) as client, client.stream("GET", "/events/companion") as response:
        assert response.status_code == HTTP_OK
        assert next(response.iter_lines()) is not None
    assert presence.is_present(T0 + timedelta(minutes=3)) is False


def test_companion_address_leaves_out_port_80() -> None:
    tracker, finder = make_tracker()
    tracker.refresh()
    assert companion_address(tracker, 80) == "192.0.2.10"
    assert companion_address(tracker, PORT) == "192.0.2.10:8080"
    finder.address = None
    tracker.refresh()
    assert companion_address(tracker, PORT) is None


def test_search_blank_returns_nothing_without_asking_tmdb() -> None:
    catalog = FakeCatalog()
    tracker, _finder = make_tracker()
    app = create_app(
        Engine(), catalog, fixed_clock(), poster_url, WebOptions(port=PORT, address_tracker=tracker)
    )
    with TestClient(app) as client:
        assert client.get("/api/search", params={"name": "   "}).json() == []
        assert catalog.search_calls == []


def test_search_removes_doubles_limits_to_twenty_and_words_results() -> None:
    duplicates = [
        Candidate(TitleKind.MOVIE, 1, "Amélie & <Friends>", "Amélie & <Friends>", 2021, "/a.svg"),
        Candidate(TitleKind.MOVIE, 1, "Amélie & <Friends>", "Amélie & <Friends>", 2021, "/a.svg"),
    ]
    many = [
        Candidate(TitleKind.MOVIE, index + 10, f"Title {index}", f"Title {index}", 2020)
        for index in range(SEARCH_LIMIT + 5)
    ]
    catalog = FakeCatalog(candidates=duplicates + many)
    tracker, _finder = make_tracker()
    app = create_app(
        Engine(), catalog, fixed_clock(), poster_url, WebOptions(port=PORT, address_tracker=tracker)
    )
    with TestClient(app) as client:
        response = client.get("/api/search", params={"name": "  Amélie "})

    assert response.status_code == HTTP_OK
    results = response.json()
    assert len(results) == SEARCH_LIMIT
    assert catalog.search_calls == [("Amélie", None)]
    assert results[0]["name"] == "Amélie & <Friends>"
    assert results[0]["meta"] == "Movie · 2021"
    assert results[0]["poster_url"] == "https://images.test/w185/a.svg"
    assert len({(item["kind"], item["tmdb_id"]) for item in results}) == SEARCH_LIMIT


def test_catalog_error_gives_502_without_details_in_answer(
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret = "secret detail"
    catalog = FakeCatalog(search_error=CatalogError(secret), details_error=CatalogError(secret))
    tracker, _finder = make_tracker()
    app = create_app(
        Engine(), catalog, fixed_clock(), poster_url, WebOptions(port=PORT, address_tracker=tracker)
    )
    with caplog.at_level(logging.WARNING), TestClient(app) as client:
        search = client.get("/api/search", params={"name": "Night"})
        pick = client.post("/api/pick", json={"kind": "movie", "tmdb_id": 11})

    for response in (search, pick):
        assert response.status_code == HTTP_BAD_GATEWAY
        assert response.json() == {"detail": TMDB_MESSAGE}
        assert secret not in response.text
    assert secret in caplog.text


def test_pick_then_pause_resume_and_end() -> None:
    catalog = FakeCatalog(title=NIGHT_EXPRESS)
    tracker, _finder = make_tracker()
    engine = Engine()
    app = create_app(
        engine, catalog, fixed_clock(), poster_url, WebOptions(port=PORT, address_tracker=tracker)
    )
    with TestClient(app) as client:
        pick = client.post("/api/pick", json={"kind": "movie", "tmdb_id": 11})
        assert pick.status_code == HTTP_NO_CONTENT
        assert catalog.details_calls == [(TitleKind.MOVIE, 11)]
        choice = engine.state(T0).choice
        assert isinstance(choice, ManualPick)
        assert choice.title == NIGHT_EXPRESS

        assert client.post("/api/pick/pause").status_code == HTTP_NO_CONTENT
        paused = engine.state(T0).choice
        assert isinstance(paused, ManualPick)
        assert paused.paused_at is not None
        assert client.post("/api/pick/resume").status_code == HTTP_NO_CONTENT
        resumed = engine.state(T0).choice
        assert isinstance(resumed, ManualPick)
        assert resumed.paused_at is None
        assert client.post("/api/pick/end").status_code == HTTP_NO_CONTENT
        assert engine.state(T0).choice is None


def test_pick_rejects_forms() -> None:
    catalog = FakeCatalog()
    tracker, _finder = make_tracker()
    app = create_app(
        Engine(), catalog, fixed_clock(), poster_url, WebOptions(port=PORT, address_tracker=tracker)
    )
    with TestClient(app) as client:
        response = client.post("/api/pick", data={"kind": "movie", "tmdb_id": "11"})
    assert response.status_code == HTTP_UNPROCESSABLE


def test_cross_site_changes_are_refused_but_get_head_and_same_origin_allowed() -> None:
    catalog = FakeCatalog()
    tracker, _finder = make_tracker()
    app = create_app(
        Engine(), catalog, fixed_clock(), poster_url, WebOptions(port=PORT, address_tracker=tracker)
    )
    with TestClient(app) as client:
        assert (
            client.post("/api/pick/pause", headers={"Origin": "http://evil.example"}).status_code
            == HTTP_FORBIDDEN
        )
        assert (
            client.post("/api/pick/pause", headers={"Origin": "http://testserver:8080"}).status_code
            == HTTP_FORBIDDEN
        )
        assert (
            client.post("/api/pick/pause", headers={"Origin": "http://testserver"}).status_code
            == HTTP_NO_CONTENT
        )
        assert (
            client.post("/api/pick/pause", headers={"Origin": "https://testserver"}).status_code
            == HTTP_FORBIDDEN
        )
        same_host = {"Host": "192.0.2.10:8080", "Origin": "http://192.0.2.10:8080"}
        assert client.post("/api/pick/end", headers=same_host).status_code == HTTP_NO_CONTENT
        assert (
            client.get("/display", headers={"Origin": "http://evil.example"}).status_code == HTTP_OK
        )
        assert (
            client.head("/display", headers={"Origin": "http://evil.example"}).status_code
            == HTTP_OK
        )
