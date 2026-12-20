"""Tests for keeping poster files on the device."""

from __future__ import annotations

import asyncio
import os
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import TypeVar

import pytest

from onesheet.background import run_in_daemon as real_run_in_daemon
from onesheet.poster_store import PosterStore

T = TypeVar("T")
FIVE_SECONDS = 5.0
DAY_SECONDS = 24 * 60 * 60
OLD_DAYS = 150


def _run[T](coroutine: Awaitable[T]) -> T:
    async def scenario() -> T:
        async with asyncio.timeout(FIVE_SECONDS):
            return await coroutine

    return asyncio.run(scenario())


def _age(path: Path, days: int) -> None:
    old = time.time() - days * DAY_SECONDS
    os.utime(path, (old, old))


def test_save_read_and_keep_valid_posters(tmp_path: Path) -> None:
    folder = tmp_path / "posters"
    store = PosterStore(folder)

    async def scenario() -> bytes | None:
        await store.save("/Ab-1_2.jpg", b"first")
        await store.save("/other.png", b"second")
        return await store.file("/Ab-1_2.jpg")

    content = _run(scenario())
    assert content == b"first"
    assert store.has("/Ab-1_2.jpg")
    assert store.has("/other.png")
    assert _run(store.file("/missing.jpg")) is None


@pytest.mark.parametrize(
    "name",
    [
        "/../a.jpg",
        "/sub/a.jpg",
        "/a.b.jpg",
        "/a.exe",
        "a.jpg",
        "/",
        "//a.jpg",
        "/a.jpg/",
        "/a.jpg.tmp",
        "/a%2Fb.jpg",
    ],
)
def test_refused_names_never_leave_the_folder(tmp_path: Path, name: str) -> None:
    folder = tmp_path / "posters"
    outside = tmp_path / "outside.jpg"
    outside.write_bytes(b"outside")
    store = PosterStore(folder)

    async def scenario() -> None:
        assert await store.file(name) is None
        with pytest.raises(ValueError):
            await store.save(name, b"bad")
        await store.keep_only([name])

    assert not store.has(name)
    _run(scenario())
    assert not folder.exists()
    assert outside.read_bytes() == b"outside"


def test_has_answers_from_memory_at_one_hundred_forty_nine_and_fifty_days(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "posters"
    store = PosterStore(folder)
    _run(store.save("/young.jpg", b"young"))
    _run(store.save("/old.jpg", b"old"))
    _age(folder / "old.jpg", OLD_DAYS)

    loaded = PosterStore(folder)
    assert loaded.has("/young.jpg") is True
    assert loaded.has("/old.jpg") is False

    _age(folder / "young.jpg", OLD_DAYS - 1)
    assert loaded.has("/young.jpg") is True
    (folder / "young.jpg").unlink()
    assert loaded.has("/young.jpg") is True


def test_keep_only_deletes_other_old_and_unfinished_files(tmp_path: Path) -> None:
    folder = tmp_path / "posters"
    store = PosterStore(folder)
    _run(store.save("/keep.jpg", b"keep"))
    _run(store.save("/other.png", b"other"))
    _run(store.save("/old.jpg", b"old"))
    _age(folder / "old.jpg", OLD_DAYS)
    unfinished = folder / ".keep.jpg.abcd.tmp"
    unfinished.write_bytes(b"half")
    (folder / "readme.txt").write_text("not an image")

    _run(store.keep_only(["/keep.jpg", "/old.jpg", "/../bad.jpg"]))
    remaining = sorted(entry.name for entry in folder.iterdir())

    assert remaining == ["keep.jpg"]
    assert store.has("/keep.jpg") is True
    assert store.has("/other.png") is False
    assert store.has("/old.jpg") is False
    assert not unfinished.exists()


def test_a_failed_write_keeps_the_old_poster_and_removes_the_temp_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "posters"
    store = PosterStore(folder)
    _run(store.save("/a.jpg", b"good"))

    def refuse_replace(_source: object, _target: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr("onesheet.poster_store.os.replace", refuse_replace)
    with pytest.raises(OSError, match="disk full"):
        _run(store.save("/a.jpg", b"new"))
    monkeypatch.undo()

    assert (folder / "a.jpg").read_bytes() == b"good"
    assert [entry.name for entry in folder.iterdir()] == ["a.jpg"]
    assert _run(store.file("/a.jpg")) == b"good"


def test_reading_writing_and_deleting_run_in_daemon(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = 0
    original = real_run_in_daemon
    expected_runs = 3

    def counting(function: Callable[[], object]) -> asyncio.Future[object]:
        nonlocal calls
        calls += 1
        return original(function)

    monkeypatch.setattr("onesheet.poster_store.run_in_daemon", counting)
    store = PosterStore(tmp_path / "posters")

    async def scenario() -> None:
        await store.save("/a.jpg", b"a")
        await store.file("/a.jpg")
        await store.keep_only(["/a.jpg"])

    _run(scenario())
    assert calls == expected_runs
