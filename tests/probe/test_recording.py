"""Tests for JSON Lines recordings."""

import json
import os
import threading
from datetime import UTC, datetime
from pathlib import Path

import pytest

from onesheet.cast.entries import Entry, Kind
from onesheet.cast.messages import MEDIA_NAMESPACE, RECEIVER_NAMESPACE
from onesheet.probe.recording import (
    RecordingReadError,
    RecordingWriter,
    read_recording,
)


def make_entry(
    kind: Kind = Kind.NOTE,
    player: str | None = "00000000-0000-0000-0000-000000000001",
    data: dict[str, object] | None = None,
) -> Entry:
    return Entry(
        time=datetime(2026, 12, 20, 20, 15, 3, 120000, tzinfo=UTC),
        kind=kind,
        player=player,
        data={"text": "déjà vu"} if data is None else data,
    )


def test_writing_then_reading_gives_equal_entries(tmp_path: Path) -> None:
    path = tmp_path / "recording.jsonl"
    entries = [
        make_entry(),
        make_entry(
            kind=Kind.MESSAGE, player=None, data={"namespace": "urn:x-cast:com.google.cast.media"}
        ),
    ]
    with RecordingWriter(path) as writer:
        for entry in entries:
            writer.write(entry)

    assert read_recording(path) == entries


def test_entries_are_on_disk_before_writer_is_closed(tmp_path: Path) -> None:
    path = tmp_path / "recording.jsonl"
    writer = RecordingWriter(path)
    try:
        writer.write(make_entry())
        assert read_recording(path) == [make_entry()]
    finally:
        writer.close()


def test_write_syncs_each_entry_to_disk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "recording.jsonl"
    synced_fds: list[int] = []
    monkeypatch.setattr(os, "fsync", synced_fds.append)
    writer = RecordingWriter(path)
    try:
        writer.write(make_entry())
        synced_fds.clear()
        writer.write(make_entry())
        assert len(synced_fds) == 1
    finally:
        writer.close()


def test_many_threads_write_only_whole_lines(tmp_path: Path) -> None:
    path = tmp_path / "recording.jsonl"
    entries = [make_entry(data={"text": f"note-{index}"}) for index in range(200)]

    def write_entries(start: int) -> None:
        for entry in entries[start::4]:
            writer.write(entry)

    with RecordingWriter(path) as writer:
        threads = [threading.Thread(target=write_entries, args=(index,)) for index in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == len(entries)
    for line in lines:
        json.loads(line)
    assert sorted(read_recording(path), key=lambda entry: entry.data["text"]) == sorted(
        entries, key=lambda entry: entry.data["text"]
    )


def test_unicode_line_separators_stay_inside_one_entry(tmp_path: Path) -> None:
    path = tmp_path / "recording.jsonl"
    entry = make_entry(data={"text": "before\u2028middle\u0085after"})
    with RecordingWriter(path) as writer:
        writer.write(entry)

    assert read_recording(path) == [entry]


def test_write_after_close_is_ignored(tmp_path: Path) -> None:
    path = tmp_path / "recording.jsonl"
    writer = RecordingWriter(path)
    writer.write(make_entry())
    writer.close()

    writer.write(make_entry(data={"text": "too late"}))

    assert read_recording(path) == [make_entry()]


def test_namespaces_are_defined_in_cast_messages() -> None:
    assert RECEIVER_NAMESPACE == "urn:x-cast:com.google.cast.receiver"
    assert MEDIA_NAMESPACE == "urn:x-cast:com.google.cast.media"


def test_damaged_last_line_is_skipped(tmp_path: Path) -> None:
    path = tmp_path / "recording.jsonl"
    with RecordingWriter(path) as writer:
        writer.write(make_entry())
    with path.open("a", encoding="utf-8") as file:
        file.write('{"time": "2026-12-20T20:15:03')

    assert read_recording(path) == [make_entry()]


def test_power_cut_inside_accented_letter_skips_last_line(tmp_path: Path) -> None:
    path = tmp_path / "recording.jsonl"
    entry = make_entry()
    with RecordingWriter(path) as writer:
        writer.write(entry)
    partial_line = (
        b'{"time": "2026-12-20T20:15:03.120000+00:00", "kind": "note", '
        b'"player": null, "data": {"text": "'
    ) + "é".encode()[:1]
    path.write_bytes(path.read_bytes() + partial_line)

    assert read_recording(path) == [entry]


def test_damaged_line_before_the_end_reports_its_number(tmp_path: Path) -> None:
    path = tmp_path / "recording.jsonl"
    with RecordingWriter(path) as writer:
        writer.write(make_entry())
    with path.open("a", encoding="utf-8") as file:
        file.write("not json\n")
    with RecordingWriter(path) as writer:
        writer.write(make_entry())

    with pytest.raises(RecordingReadError, match="line 2"):
        read_recording(path)
