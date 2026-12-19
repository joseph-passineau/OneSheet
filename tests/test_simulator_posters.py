"""Tests for the simulator's extra posters, offline mode and temporary folders."""

from __future__ import annotations

import io
import time
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from engine_helpers import T0
from fastapi.testclient import TestClient
from runner_helpers import FakeClock
from web_app_helpers import free_port
from web_helpers import FakeCatalog

from onesheet.display_content import DisplayState
from onesheet.match_command import TOKEN_ENV
from onesheet.poster_store import download_poster
from onesheet.simulator import command as simulator_command
from onesheet.simulator import offline as simulator_offline
from onesheet.simulator.catalog import TITLES
from onesheet.simulator.routes import SIMULATOR_POSTERS
from onesheet.tmdb_parsing import CatalogError
from onesheet.web.display_view import build_display_view

COMPANION_ADDRESS = "192.0.2.10:8080"
WAIT_SECONDS = 5.0
POLL_SECONDS = 0.02
HTTP_BAD_GATEWAY = 502
THREE_TITLES = 3
TWO_MORE_POSTERS = 2
THREE_MORE_POSTERS = 3


class ReturningServer:
    exit_code = 0

    def run(self) -> None:
        pass


def _run_simulator(
    monkeypatch: pytest.MonkeyPatch,
    argv: list[str],
    env: dict[str, str] | None = None,
    clock: FakeClock | None = None,
    inspect: Any = None,
) -> tuple[int, str, Any]:
    captured: list[Any] = []

    def create_server(app: Any, _host: str, _port: int) -> ReturningServer:
        captured.append(app)
        if inspect is not None:
            inspect(app)
        return ReturningServer()

    monkeypatch.setattr(simulator_command, "create_server", create_server)
    if clock is not None:
        monkeypatch.setattr(simulator_command, "local_clock", clock)
    output = io.StringIO()
    code = simulator_command.main(
        ["--port", str(free_port()), *argv],
        env={} if env is None else env,
        stdout=output,
    )
    return code, output.getvalue(), captured[-1]


def test_three_made_up_titles_have_other_posters_and_every_file_exists() -> None:
    with_others = [title for title in TITLES if title.other_poster_paths]
    assert len(with_others) == THREE_TITLES
    for title in with_others:
        assert TWO_MORE_POSTERS <= len(title.other_poster_paths) <= THREE_MORE_POSTERS
        for path in (title.poster_path, *title.other_poster_paths):
            assert path is not None
            assert (SIMULATOR_POSTERS / path.lstrip("/")).is_file()
    assert any(not title.other_poster_paths for title in TITLES)


def test_made_up_posters_count_as_stored_and_show_offline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = FakeClock(T0)
    code, _output, app = _run_simulator(monkeypatch, ["--offline"], clock=clock)

    assert code == 0
    assert app.state.poster_store.has("/last-lighthouse.svg") is True
    assert app.state.poster_store.has("/hollow-orbit-2.svg") is True
    shown_at = T0 + timedelta(minutes=61)
    with TestClient(app) as client:
        deadline = time.monotonic() + WAIT_SECONDS
        content = app.state.engine.state(shown_at).content
        while content.state is not DisplayState.IDLE and time.monotonic() < deadline:
            time.sleep(POLL_SECONDS)
            content = app.state.engine.state(shown_at).content
        view = build_display_view(
            app.state.engine.state(shown_at),
            simulator_offline.simulator_display_poster_url,
            COMPANION_ADDRESS,
        )
        image = client.get("/posters/offline.jpg")

    assert content.state is DisplayState.IDLE
    assert view.poster is not None
    assert view.poster.url.startswith("/simulator/posters/")
    assert image.status_code == HTTP_BAD_GATEWAY


def test_real_titles_uses_a_temporary_folder_deleted_at_the_end(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        simulator_command,
        "TmdbCatalog",
        lambda _client, _language: FakeCatalog(),
    )
    code, _output, app = _run_simulator(
        monkeypatch, ["--real-titles"], env={TOKEN_ENV: "fake-token"}
    )
    folder = app.state.poster_store.folder

    assert code == 0
    assert folder.name.startswith("onesheet-simulator-")
    assert not folder.exists()


def test_offline_makes_tmdb_and_image_requests_fail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    checked: list[bool] = []

    def inspect(app: Any) -> None:
        with pytest.raises(CatalogError):
            app.state.catalog.search("Night Express", None)
        with pytest.raises(CatalogError):
            download_poster(app.state.image_client, "/poster.jpg")
        checked.append(True)

    code, _output, _app = _run_simulator(
        monkeypatch,
        ["--real-titles", "--offline"],
        env={TOKEN_ENV: "fake-token"},
        inspect=inspect,
    )
    assert code == 0
    assert checked == [True]


def test_fast_turns_the_minutes_into_seconds_and_the_page_says_so(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = FakeClock(T0)
    code, _output, app = _run_simulator(monkeypatch, ["--fast"], clock=clock)
    with TestClient(app) as client:
        page = client.get("/simulator").text

    assert code == 0
    assert app.state.timing.minute == timedelta(seconds=1)
    assert "poster turns" in page
    assert "seconds instead of minutes" in page


def test_real_titles_never_opens_a_file_in_the_home_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        simulator_command,
        "TmdbCatalog",
        lambda _client, _language: FakeCatalog(),
    )
    monkeypatch.setattr(Path, "home", classmethod(lambda _cls: tmp_path))
    code, _output, app = _run_simulator(
        monkeypatch, ["--real-titles"], env={TOKEN_ENV: "fake-token"}
    )

    assert code == 0
    assert app.state.database is not None
    assert list(tmp_path.rglob("*")) == []
