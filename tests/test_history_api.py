"""Tests for the history API, its wording and history changes."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

from fastapi.testclient import TestClient
from history_helpers import START, make_play
from idle_helpers import make_title
from runner_helpers import FakeClock
from web_app_helpers import (
    make_idle_display_app,
    make_service_app,
    seed_cached_history,
)
from web_helpers import FakeCatalog

from onesheet.database import open_database
from onesheet.display_content import DisplayState
from onesheet.history import History
from onesheet.title_cache import TitleCache
from onesheet.titles import TitleKind

HTTP_OK = 200
HTTP_NO_CONTENT = 204
HTTP_NOT_FOUND = 404
CERTIFICATION_PG = "PG"


def _seed_history(path: Path) -> None:
    connection = open_database(path)
    cache = TitleCache(connection)
    history = History(connection)
    lighthouse = make_title(10, "The Last Lighthouse", certification="PG")
    show = make_title(
        20,
        "Hollow Orbit",
        kind=TitleKind.TV,
        certification="14+",
        poster="/hollow-orbit.svg",
    )
    unrated = make_title(30, "No Rating Film", certification=None, poster="/no-rating.svg")
    for title in (lighthouse, show, unrated):
        cache.save_title(title, "en-CA", START)
    history.save(
        make_play(
            "lighthouse",
            tmdb_id=10,
            started_at=START,
            last_shown_at=datetime(2026, 12, 14, 20, 0, tzinfo=UTC),
        )
    )
    for index in range(6):
        history.save(
            make_play(
                f"tv-{index}",
                tmdb_id=20,
                kind=TitleKind.TV,
                started_at=START,
                last_shown_at=datetime(2026, 12, 12, 20, 0, tzinfo=UTC),
                reported_title="Hollow Orbit",
            )
        )
    history.save(
        make_play(
            "unrated",
            tmdb_id=30,
            started_at=START,
            last_shown_at=datetime(2026, 12, 11, 20, 0, tzinfo=UTC),
            reported_title="No Rating Film",
        )
    )
    connection.close()


def _history_lines(client: TestClient) -> list[dict[str, object]]:
    response = client.get("/api/history")
    assert response.status_code == HTTP_OK
    return cast(list[dict[str, object]], response.json()["lines"])


def test_get_history_words_each_line_with_poster_and_limit_note(
    tmp_path: Path,
) -> None:
    path = tmp_path / "onesheet.db"
    _seed_history(path)
    # The uncached title is reported by a player, not in TMDB details.
    connection = open_database(path)
    History(connection).save(
        make_play(
            "reported",
            tmdb_id=40,
            started_at=START,
            last_shown_at=datetime(2026, 12, 10, 20, 0, tzinfo=UTC),
            reported_title="Paper Foxes",
        )
    )
    connection.close()
    app = make_service_app(tmp_path, catalog=FakeCatalog(title=None))
    with TestClient(app) as client:
        lines = _history_lines(client)
        client.put(
            "/api/settings/idle",
            json={
                "kinds": ["previously-shown"],
                "rating_limit": "any",
                "time_per_poster_seconds": 60,
            },
        )
        unlisted = _history_lines(client)

    assert [line["tmdb_id"] for line in lines] == [10, 20, 30, 40]
    lighthouse, show, unrated, reported = lines
    assert lighthouse["name"] == "The Last Lighthouse"
    assert lighthouse["meta"] == "Movie \u00b7 PG"
    assert lighthouse["played"] == "Played December 14"
    assert lighthouse["poster_url"] == "https://images.test/w185/lighthouse.svg"
    assert lighthouse["note"] is None
    assert show["name"] == "Hollow Orbit"
    assert show["meta"] == "TV show \u00b7 14+"
    assert show["played"] == "Played 6 times, last December 12"
    assert show["poster_url"] == "https://images.test/w185/hollow-orbit.svg"
    assert show["note"] == "Above your rating limit, not shown"
    assert unrated["meta"] == "Movie"
    assert unrated["note"] == "No rating, not shown"
    assert reported["name"] == "Paper Foxes"
    assert reported["meta"] == "Movie"
    assert reported["poster_url"] is None
    assert reported["note"] == "No rating, not shown"
    assert all(line["note"] is None for line in unlisted)


def test_a_play_only_needs_its_reported_name_when_details_are_missing(
    tmp_path: Path,
) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    History(connection).save(make_play("reported", tmdb_id=50, reported_title="Reported Title"))
    connection.close()
    app = make_service_app(tmp_path, catalog=FakeCatalog(title=None))
    with TestClient(app) as client:
        lines = _history_lines(client)
    assert len(lines) == 1
    assert lines[0]["name"] == "Reported Title"
    assert lines[0]["poster_url"] is None


def test_history_remove_restore_and_clear_requests(tmp_path: Path) -> None:
    path = tmp_path / "onesheet.db"
    _seed_history(path)
    app = make_service_app(tmp_path, catalog=FakeCatalog(title=None))
    with TestClient(app) as client:
        assert [line["tmdb_id"] for line in _history_lines(client)] == [10, 20, 30]
        removed = client.post("/api/history/remove", json={"kind": "movie", "tmdb_id": 10})
        hidden = _history_lines(client)
        restored = client.post("/api/history/restore", json={"kind": "movie", "tmdb_id": 10})
        after_restore = _history_lines(client)
        again = client.post("/api/history/restore", json={"kind": "movie", "tmdb_id": 10})
        cleared = client.post("/api/history/clear")
        empty = _history_lines(client)

    assert removed.status_code == HTTP_NO_CONTENT
    assert [line["tmdb_id"] for line in hidden] == [20, 30]
    assert restored.status_code == HTTP_NO_CONTENT
    assert [line["tmdb_id"] for line in after_restore] == [10, 20, 30]
    assert again.status_code == HTTP_NOT_FOUND
    assert again.json() == {"detail": "This can no longer be undone."}
    assert cleared.status_code == HTTP_NO_CONTENT
    assert empty == []


def test_restore_after_purge_cannot_be_undone(tmp_path: Path) -> None:
    path = tmp_path / "onesheet.db"
    _seed_history(path)
    clock = FakeClock(START)
    app = make_service_app(tmp_path, catalog=FakeCatalog(title=None), clock=clock)
    with TestClient(app) as client:
        client.post("/api/history/remove", json={"kind": "movie", "tmdb_id": 10})
        clock.now = START + timedelta(minutes=10)
        app.state.history.purge(clock.now)
        response = client.post("/api/history/restore", json={"kind": "movie", "tmdb_id": 10})
    assert response.status_code == HTTP_NOT_FOUND
    assert response.json() == {"detail": "This can no longer be undone."}


def test_history_changes_update_the_engine_without_a_restart(
    tmp_path: Path,
) -> None:
    title = seed_cached_history(tmp_path)
    app, engine = make_idle_display_app(tmp_path, title)
    with TestClient(app) as client:
        before = engine.state(START).content
        client.post("/api/history/remove", json={"kind": "movie", "tmdb_id": 10})
        removed = engine.state(START).content
        client.post("/api/history/restore", json={"kind": "movie", "tmdb_id": 10})
        restored = engine.state(START).content
        client.post("/api/history/clear")
        cleared = engine.state(START).content

    assert before.state is DisplayState.IDLE
    assert before.poster is not None and before.poster.title == "The Last Lighthouse"
    assert removed.state is DisplayState.NOTICE
    assert restored.state is DisplayState.IDLE
    assert cleared.state is DisplayState.NOTICE
