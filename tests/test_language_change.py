"""Tests for changing the poster language without a restart."""

from __future__ import annotations

import asyncio
from datetime import date, timedelta
from pathlib import Path

import pytest
from engine_helpers import T0, matched, start_film
from fastapi.testclient import TestClient
from history_helpers import START
from idle_helpers import make_history
from web_app_helpers import make_service_app, seed_cached_history

from onesheet.database import open_database
from onesheet.engine import Engine
from onesheet.idle_updater import IdleConfig, IdleUpdater
from onesheet.settings import IdleKind, IdleSettings
from onesheet.title_cache import TitleCache
from onesheet.titles import Candidate, Title, TitleKind

HTTP_NO_CONTENT = 204
FIVE_SECONDS = 5.0


def _title(name: str, tmdb_id: int = 10) -> Title:
    return Title(
        kind=TitleKind.MOVIE,
        tmdb_id=tmdb_id,
        name=name,
        year=2024,
        runtime=timedelta(minutes=100),
        certification="PG",
        poster_path="/poster.jpg",
    )


def test_engine_forgets_match_results_and_requires_a_new_lookup() -> None:
    engine = Engine()
    start_film(engine)
    request = engine.match_requests(T0)[0]
    engine.match_finished(request, matched(_title("Old Name")), T0)
    assert engine.match_requests(T0) == []

    engine.forget_matches()
    assert engine.match_requests(T0) == [request]


def test_replacing_the_manual_pick_title_keeps_when_it_started() -> None:
    engine = Engine()
    engine.pick(_title("Old Name"), T0)
    assert engine.manual_pick_title() == _title("Old Name")
    engine.replace_pick_title(_title("New Name"))
    assert engine.manual_pick_title() == _title("New Name")
    state = engine.state(T0 + timedelta(seconds=10))
    assert state.choice is not None
    assert state.content.poster is not None
    assert state.content.poster.title == "New Name"


def test_replacing_the_manual_pick_title_ignores_a_different_title() -> None:
    engine = Engine()
    original = _title("Original", tmdb_id=10)
    engine.pick(original, T0)
    engine.replace_pick_title(_title("Other", tmdb_id=11))
    assert engine.manual_pick_title() == original
    same_id_other_kind = Title(
        kind=TitleKind.TV,
        tmdb_id=10,
        name="A show",
        year=2024,
        runtime=timedelta(minutes=30),
    )
    engine.replace_pick_title(same_id_other_kind)
    assert engine.manual_pick_title() == original


def test_title_cache_can_fallback_to_an_older_language_until_the_new_one_arrives(
    tmp_path: Path,
) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    try:
        cache = TitleCache(connection)
        english = _title("English Name")
        cache.save_title(english, "en-CA", START)
        assert cache.get_title_in_any_language(TitleKind.MOVIE, 10, START) == english
        french = _title("Nom francais")
        cache.save_title(french, "fr-CA", START + timedelta(minutes=1))
        assert (
            cache.get_title_in_any_language(TitleKind.MOVIE, 10, START + timedelta(minutes=1))
            == french
        )
        assert (
            cache.get_title_in_any_language(
                TitleKind.MOVIE, 10, START + timedelta(days=150, minutes=1)
            )
            is None
        )
    finally:
        connection.close()


class _LanguageCatalog:
    def __init__(self, new_title: Title) -> None:
        self.new_title = new_title
        self.calls: list[tuple[TitleKind, int]] = []

    def details(self, kind: TitleKind, tmdb_id: int) -> Title:
        self.calls.append((kind, tmdb_id))
        return self.new_title

    def released_between(self, first: date, last: date) -> list[Candidate]:
        return []


def test_idle_updater_fetches_the_new_language_and_keeps_the_old_one_meanwhile(
    tmp_path: Path,
) -> None:
    connection = open_database(tmp_path / "onesheet.db")
    try:
        cache = TitleCache(connection)
        old = _title("Old Name")
        new = _title("New Name")
        cache.save_title(old, "en-CA", START)
        catalog = _LanguageCatalog(new)
        history = make_history(old)
        updater = IdleUpdater(
            catalog,
            cache,
            lambda: START,
            IdleConfig(
                settings=lambda: IdleSettings(kinds=(IdleKind.PREVIOUSLY_SHOWN,)),
                history=lambda: [history],
                language="en-CA",
            ),
        )
        before = updater.current_lists()
        assert [title.name for title in before.details.values()] == ["Old Name"]

        updater.set_language("fr-CA")
        still_old = updater.current_lists()
        assert [title.name for title in still_old.details.values()] == ["Old Name"]

        async def refresh() -> None:
            async with asyncio.timeout(FIVE_SECONDS):
                await updater.refresh()

        asyncio.run(refresh())
        after = updater.current_lists()
        assert [title.name for title in after.details.values()] == ["New Name"]
        assert cache.get_title(TitleKind.MOVIE, 10, "en-CA", START) == old
        assert cache.get_title(TitleKind.MOVIE, 10, "fr-CA", START) == new
        assert catalog.calls == [(TitleKind.MOVIE, 10)]
    finally:
        connection.close()


def test_put_language_keeps_history_and_settings_and_fetches_the_manual_pick_again(
    tmp_path: Path,
) -> None:
    english = seed_cached_history(tmp_path)
    app = make_service_app(tmp_path)
    catalog = app.state.catalog
    french = Title(
        kind=english.kind,
        tmdb_id=english.tmdb_id,
        name="Le Dernier Phare",
        year=english.year,
        runtime=english.runtime,
        certification=english.certification,
        poster_path=english.poster_path,
        release_date=english.release_date,
        other_poster_paths=english.other_poster_paths,
    )
    catalog.title = french
    engine = app.state.engine
    engine.pick(english, START)

    with TestClient(app) as client:
        saved_idle = client.put(
            "/api/settings/idle",
            json={
                "kinds": ["previously-shown"],
                "rating_limit": "PG",
                "time_per_poster_seconds": 60,
            },
        )
        settings_before = client.get("/api/settings").json()
        history_before = client.get("/api/history").json()
        changed = client.put("/api/settings/language", json={"posters": "fr-CA"})
        settings_after = client.get("/api/settings").json()
        history_after = client.get("/api/history").json()

    assert saved_idle.status_code == HTTP_NO_CONTENT
    assert changed.status_code == HTTP_NO_CONTENT
    assert settings_after["values"]["language"] == {"posters": "fr-CA"}
    assert settings_after["values"]["idle"] == settings_before["values"]["idle"]
    assert history_after["lines"][0]["tmdb_id"] == history_before["lines"][0]["tmdb_id"]
    assert engine.manual_pick_title() == french
    assert (english.kind, english.tmdb_id) in catalog.details_calls


def test_put_language_forgets_lookups_and_sets_the_updater_language(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = make_service_app(tmp_path)
    calls: list[str] = []
    runner = app.state.runner
    updater = app.state.updater
    original_forget = runner.forget_lookups
    original_set = updater.set_language

    def record_forget() -> None:
        calls.append("forget")
        original_forget()

    def record_set(language: str) -> None:
        calls.append(language)
        original_set(language)

    monkeypatch.setattr(runner, "forget_lookups", record_forget)
    monkeypatch.setattr(updater, "set_language", record_set)
    with TestClient(app) as client:
        changed = client.put("/api/settings/language", json={"posters": "fr-CA"})
    assert changed.status_code == HTTP_NO_CONTENT
    assert calls == ["forget", "fr-CA"]
