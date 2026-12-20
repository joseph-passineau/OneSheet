"""Tests for the TMDB key stored in its own file."""

from __future__ import annotations

import logging
import os
import stat
from os import PathLike
from pathlib import Path

import pytest

from onesheet.token_store import (
    TOKEN_ENV,
    TOKEN_FILE_NAME,
    TokenFromEnvironmentError,
    TokenStore,
)

MADE_UP_TOKEN = "made-up-first-token"
MADE_UP_OTHER = "made-up-second-token"
OWNER_ONLY_MODE = 0o600


def test_the_environment_variable_wins_and_cannot_be_replaced(tmp_path: Path) -> None:
    folder = tmp_path / ".onesheet"
    folder.mkdir()
    (folder / TOKEN_FILE_NAME).write_text("made-up-file-token", encoding="utf-8")
    store = TokenStore(folder, {TOKEN_ENV: MADE_UP_TOKEN})

    assert store.token == MADE_UP_TOKEN
    assert store.from_environment is True
    with pytest.raises(TokenFromEnvironmentError):
        store.save(MADE_UP_OTHER)
    assert (folder / TOKEN_FILE_NAME).read_text(encoding="utf-8") == "made-up-file-token"


def test_the_file_is_used_without_the_environment_variable(tmp_path: Path) -> None:
    folder = tmp_path / ".onesheet"
    store = TokenStore(folder, {})
    assert store.token is None
    assert store.from_environment is False

    store.save(MADE_UP_TOKEN)
    assert store.token == MADE_UP_TOKEN
    assert store.path == folder / TOKEN_FILE_NAME
    assert store.path.read_text(encoding="utf-8") == MADE_UP_TOKEN


def test_save_replaces_the_file_and_leaves_no_temporary_file(tmp_path: Path) -> None:
    folder = tmp_path / ".onesheet"
    store = TokenStore(folder, {})
    store.save(MADE_UP_TOKEN)
    store.save(MADE_UP_OTHER)

    assert store.token == MADE_UP_OTHER
    assert [item.name for item in folder.iterdir()] == [TOKEN_FILE_NAME]


def test_a_damaged_file_counts_as_no_key_with_a_warning_without_its_content(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    folder = tmp_path / ".onesheet"
    folder.mkdir()
    (folder / TOKEN_FILE_NAME).write_bytes(b"made-up-\xff-secret")
    with caplog.at_level(logging.WARNING):
        assert TokenStore(folder, {}).token is None
    assert "made-up" not in caplog.text
    assert any(record.levelno == logging.WARNING for record in caplog.records)


def test_save_writes_another_file_then_renames_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / ".onesheet"
    replacements: list[tuple[Path, Path]] = []
    original = os.replace

    def record(source: str | PathLike[str], destination: str | PathLike[str]) -> None:
        source_path = Path(source)
        destination_path = Path(destination)
        replacements.append((source_path, destination_path))
        assert source_path.name.startswith(".tmdb-token-")
        original(source_path, destination_path)

    monkeypatch.setattr("onesheet.token_store.os.replace", record)
    TokenStore(folder, {}).save(MADE_UP_TOKEN)
    assert [destination for _source, destination in replacements] == [folder / TOKEN_FILE_NAME]
    assert not list(folder.glob(".tmdb-token-*"))


def test_blank_file_counts_as_no_key(tmp_path: Path) -> None:
    folder = tmp_path / ".onesheet"
    folder.mkdir()
    (folder / TOKEN_FILE_NAME).write_text("  \n", encoding="utf-8")
    assert TokenStore(folder, {}).token is None


def test_on_posix_the_token_file_is_readable_only_by_its_owner(tmp_path: Path) -> None:
    folder = tmp_path / ".onesheet"
    store = TokenStore(folder, {})
    store.save(MADE_UP_TOKEN)

    if os.name != "nt":
        assert stat.S_IMODE(store.path.stat().st_mode) == OWNER_ONLY_MODE
