"""Tests for the health route, the version and the page version guard."""

from __future__ import annotations

import io
import time
import tomllib
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from idle_helpers import make_title
from web_app_helpers import make_service_app
from web_helpers import FakeCatalog, fixed_clock, make_tracker, poster_url

from onesheet import __main__ as live
from onesheet.engine import Engine
from onesheet.runner import Clock
from onesheet.settings import SetupSettings
from onesheet.version import package_version
from onesheet.web.app import create_app
from onesheet.web.app_options import WebOptions
from onesheet.web.view_builder import ViewParts, make_view_builder

MADE_UP_VERSION = "9.9.9"
HTTP_OK = 200
HTTP_NO_CONTENT = 204
READY_WAIT_SECONDS = 2.0


def _app(
    tmp_path: Path,
    *,
    version: str = MADE_UP_VERSION,
    engine: Engine | None = None,
) -> tuple[FastAPI, Engine, Clock]:
    tracker, _finder = make_tracker()
    clock = fixed_clock()
    chosen_engine = Engine() if engine is None else engine
    app = create_app(
        chosen_engine,
        FakeCatalog(),
        clock,
        poster_url,
        WebOptions(
            port=8080,
            address_tracker=tracker,
            database_path=tmp_path / "onesheet.db",
            package_version=version,
        ),
    )
    return app, chosen_engine, clock


def test_health_reports_version_playing_and_ready_without_a_title_or_pin(
    tmp_path: Path,
) -> None:
    engine = Engine()
    engine.pick(make_title(10, "Secret Title"), fixed_clock()())
    app, _engine, _clock = _app(tmp_path, engine=engine)
    app.state.settings_store.save_setup(SetupSettings(done=True))
    with TestClient(app) as client:
        deadline = time.monotonic() + READY_WAIT_SECONDS
        body: dict[str, object] = {}
        while time.monotonic() < deadline:
            body = client.get("/api/health").json()
            if body["ready"]:
                break
            time.sleep(0.01)
        assert body == {"version": MADE_UP_VERSION, "playing": True, "ready": True}
        assert "Secret Title" not in str(body)

        assert client.put("/api/pin", json={"pin": "7391"}).status_code == HTTP_NO_CONTENT
        client.cookies.clear()
        open_response = client.get("/api/health")
        assert open_response.status_code == HTTP_OK
        assert open_response.json() == body


def test_health_is_not_ready_before_the_first_view_is_published(tmp_path: Path) -> None:
    app, _engine, _clock = _app(tmp_path)
    response = TestClient(app).get("/api/health")
    assert response.status_code == HTTP_OK
    assert response.json() == {
        "version": MADE_UP_VERSION,
        "playing": False,
        "ready": False,
    }


def test_the_version_comes_from_pyproject(tmp_path: Path) -> None:
    pyproject = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    assert package_version() == pyproject["project"]["version"]


def test_version_flag_prints_the_version_without_opening_the_database(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(live, "package_version", lambda: MADE_UP_VERSION)
    output = io.StringIO()
    code = live.main(["--version"], stdout=output, home=tmp_path)
    assert code == 0
    assert output.getvalue().strip() == MADE_UP_VERSION
    assert not (tmp_path / ".onesheet").exists()


def test_both_views_and_pages_carry_the_version(tmp_path: Path) -> None:
    app, engine, clock = _app(tmp_path)
    builder = make_view_builder(
        ViewParts(
            display_poster_url=poster_url,
            companion_poster_url=poster_url,
            tracker=app.state.address_tracker,
            port=8080,
            settings_store=app.state.settings_store,
            presence=app.state.presence,
            version=MADE_UP_VERSION,
        )
    )
    display, companion = builder(engine.state(clock()), clock())
    assert display.version == MADE_UP_VERSION
    assert companion.version == MADE_UP_VERSION
    with TestClient(app) as client:
        for path in ("/", "/display"):
            page = client.get(path)
            assert f'<meta name="onesheet-version" content="{MADE_UP_VERSION}">' in page.text


def test_existing_service_apps_still_get_the_package_version(tmp_path: Path) -> None:
    app = make_service_app(tmp_path)
    with TestClient(app) as client:
        body = client.get("/api/health").json()
    assert body["version"] == package_version()
