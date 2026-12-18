"""Tests for command review fixes."""

from __future__ import annotations

import io
from collections.abc import Callable
from pathlib import Path

import pytest

from onesheet.cast.entries import Entry, Kind
from onesheet.probe import command
from onesheet.probe.recording import RecordingWriter


class NetworkErrorRecorder:
    def __init__(self, record: Callable[[Entry], None], addresses: list[str] | None = None) -> None:
        self.record = record
        self.addresses = addresses

    def __enter__(self) -> NetworkErrorRecorder:
        raise OSError("network unavailable")

    def __exit__(self, *_exc_info: object) -> None:
        pass


class EmptyRecorder:
    def __init__(self, record: Callable[[Entry], None], addresses: list[str] | None = None) -> None:
        self.record = record
        self.addresses = addresses

    def __enter__(self) -> EmptyRecorder:
        return self

    def __exit__(self, *_exc_info: object) -> None:
        pass


def test_network_error_prints_one_sentence_and_returns_one(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(command, "PlayerRecorder", NetworkErrorRecorder)
    stdout = io.StringIO()

    code = command.main([], stdin=io.StringIO("q\n"), stdout=stdout, home=tmp_path)

    assert code == 1
    output = stdout.getvalue()
    assert (
        "Could not use the network. Check that this computer is connected, then try again."
        in output
    )
    assert "Recording saved to:" not in output


def test_recording_path_is_printed_before_summary_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(command, "PlayerRecorder", EmptyRecorder)

    def fail_summary(_entries: list[Entry]) -> list[object]:
        raise RuntimeError("summary failed")

    monkeypatch.setattr(command, "summarize", fail_summary)
    stdout = io.StringIO()

    with pytest.raises(RuntimeError, match="summary failed"):
        command.main([], stdin=io.StringIO("q\n"), stdout=stdout, home=tmp_path)

    path = next((tmp_path / "onesheet-probe").glob("*.jsonl"))
    assert str(path.resolve()) in stdout.getvalue()


def test_note_save_error_prints_message_and_continues(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FullDiskWriter(RecordingWriter):
        def write(self, entry: Entry) -> None:
            if entry.kind is Kind.NOTE:
                raise OSError("disk full")
            super().write(entry)

    monkeypatch.setattr(command, "PlayerRecorder", EmptyRecorder)
    monkeypatch.setattr(command, "RecordingWriter", FullDiskWriter)
    stdout = io.StringIO()

    code = command.main([], stdin=io.StringIO("first note\nq\n"), stdout=stdout, home=tmp_path)

    output = stdout.getvalue()
    assert code == 0
    assert "Could not save the note. Check that the disk is not full." in output
    assert "Could not use the network" not in output
    path = next((tmp_path / "onesheet-probe").glob("*.jsonl"))
    assert str(path.resolve()) in output


def test_sanitize_missing_input_prints_one_sentence(tmp_path: Path) -> None:
    input_path = tmp_path / "missing.jsonl"
    output_path = tmp_path / "output.jsonl"
    stdout = io.StringIO()

    code = command.main(["sanitize", str(input_path), str(output_path)], stdout=stdout)

    assert code == 1
    assert "Could not find the input file" in stdout.getvalue()
    assert not output_path.exists()
