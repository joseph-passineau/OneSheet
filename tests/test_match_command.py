"""Tests for the match command."""

from __future__ import annotations

import io
from datetime import timedelta

import pytest

from onesheet import match_command
from onesheet.titles import Candidate, Title, TitleKind
from onesheet.tmdb_parsing import CatalogError
from onesheet.token_store import TOKEN_ENV

TOKEN = "fake-read-access-token"
MATCHED = Title(
    kind=TitleKind.MOVIE,
    tmdb_id=10,
    name="The Last Lighthouse",
    runtime=timedelta(minutes=132),
    certification="PG",
)
CANDIDATE = Candidate(
    kind=TitleKind.MOVIE,
    tmdb_id=10,
    name="The Last Lighthouse",
    original_name="The Last Lighthouse",
    year=2024,
)
NEAR = Candidate(
    kind=TitleKind.MOVIE,
    tmdb_id=11,
    name="The Last Light",
    original_name="The Last Light",
    year=2021,
)


class StubCatalog:
    def search(self, name: str, kind: TitleKind | None) -> list[Candidate]:
        if name == "The Last Lighthouse":
            return [CANDIDATE]
        return [NEAR]

    def details(self, kind: TitleKind, tmdb_id: int) -> Title:
        return MATCHED


class FailingCatalog:
    def search(self, name: str, kind: TitleKind | None) -> list[Candidate]:
        raise CatalogError("TMDB returned status 401")

    def details(self, kind: TitleKind, tmdb_id: int) -> Title:
        raise CatalogError("TMDB returned status 401")


class FakeClient:
    def __enter__(self) -> FakeClient:
        return self

    def __exit__(self, *_args: object) -> None:
        return None


def test_missing_token_explains_what_to_do() -> None:
    stdout = io.StringIO()
    code = match_command.main(["The Last Lighthouse"], stdout=stdout, env={})
    assert code == 1
    output = stdout.getvalue()
    assert "ONESHEET_TMDB_TOKEN" in output
    assert "docs/engineering.md" in output


def test_help_shows_options(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as error:
        match_command.main(["--help"], env={})
    assert error.value.code == 0
    output = capsys.readouterr().out
    assert "--kind" in output
    assert "--year" in output
    assert "--minutes" in output


def test_command_prints_match_and_candidates(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: list[str] = []

    def make_catalog(_client: object, _language: str) -> StubCatalog:
        captured.append(TOKEN)
        return StubCatalog()

    monkeypatch.setattr(match_command, "create_client", lambda token: FakeClient())
    monkeypatch.setattr(match_command, "TmdbCatalog", make_catalog)
    stdout = io.StringIO()
    code = match_command.main(
        ["The Last Lighthouse", "--kind", "movie", "--year", "2024", "--minutes", "132"],
        stdout=stdout,
        env={TOKEN_ENV: TOKEN},
    )
    assert code == 0
    assert captured == [TOKEN]
    output = stdout.getvalue()
    assert "Matched: The Last Lighthouse (movie 10)" in output
    assert "The Last Lighthouse (2024) [movie 10]" in output


def test_command_prints_reason_and_near_matches(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(match_command, "create_client", lambda token: FakeClient())
    monkeypatch.setattr(
        match_command,
        "TmdbCatalog",
        lambda _client, _language: StubCatalog(),
    )
    stdout = io.StringIO()
    code = match_command.main(
        ["Slightly wrong", "--kind", "tv"],
        stdout=stdout,
        env={TOKEN_ENV: TOKEN},
    )
    assert code == 0
    output = stdout.getvalue()
    assert "No match: no_match" in output
    assert "The Last Light (2021) [movie 11]" in output


def test_command_prints_catalog_error_message() -> None:
    args = match_command.build_parser().parse_args(["The Last Lighthouse", "--kind", "movie"])
    stdout = io.StringIO()
    code = match_command._run(args, FailingCatalog(), stdout)
    assert code == 0
    output = stdout.getvalue()
    assert "No match: catalog_error" in output
    assert "TMDB returned status 401" in output


def test_command_prints_how_many_posters_the_matched_title_has() -> None:
    title = Title(
        kind=TitleKind.MOVIE,
        tmdb_id=10,
        name="The Last Lighthouse",
        poster_path="/main.jpg",
        other_poster_paths=("/a.jpg", "/b.jpg"),
    )

    class ManyPostersCatalog:
        def search(self, name: str, kind: TitleKind | None) -> list[Candidate]:
            return [CANDIDATE]

        def details(self, kind: TitleKind, tmdb_id: int) -> Title:
            return title

    args = match_command.build_parser().parse_args(["The Last Lighthouse"])
    stdout = io.StringIO()
    match_command._run(args, ManyPostersCatalog(), stdout)
    assert "Posters: 3" in stdout.getvalue()
