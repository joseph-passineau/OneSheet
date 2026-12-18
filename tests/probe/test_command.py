"""Tests for the probe command line interface."""

from __future__ import annotations

import io
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType

import pytest

from onesheet.cast.entries import Entry, Kind
from onesheet.probe import command
from onesheet.probe.recording import RecordingWriter, read_recording

RECEIVER = "urn:x-cast:com.google.cast.receiver"
MEDIA = "urn:x-cast:com.google.cast.media"
PLAYER_ONE = "00000000-0000-0000-0000-000000000001"


def make_entry(kind: Kind, player: str | None, data: dict[str, object]) -> Entry:
    return Entry(
        time=datetime(2026, 12, 20, 20, 0, tzinfo=UTC),
        kind=kind,
        player=player,
        data=data,
    )


class FakeRecorder:
    record_players: bool = True

    def __init__(self, record: Callable[[Entry], None], addresses: list[str] | None = None) -> None:
        self.record = record
        self.addresses = addresses
        self.stopped = False

    def __enter__(self) -> FakeRecorder:
        if self.record_players:
            self.record(
                make_entry(
                    Kind.PLAYER,
                    PLAYER_ONE,
                    {
                        "name": "Living Room",
                        "model": "Made Up",
                        "manufacturer": "Invented",
                        "cast_type": "cast",
                    },
                )
            )
            self.record(
                make_entry(
                    Kind.MESSAGE,
                    PLAYER_ONE,
                    {
                        "namespace": RECEIVER,
                        "payload": {
                            "type": "RECEIVER_STATUS",
                            "status": {
                                "applications": [
                                    {
                                        "displayName": "Example Movies",
                                        "isIdleScreen": False,
                                    }
                                ]
                            },
                        },
                    },
                )
            )
            self.record(
                make_entry(
                    Kind.MESSAGE,
                    PLAYER_ONE,
                    {
                        "namespace": MEDIA,
                        "payload": {
                            "type": "MEDIA_STATUS",
                            "status": [
                                {
                                    "media": {
                                        "duration": 7200.0,
                                        "metadata": {"title": "The Last Lighthouse"},
                                    }
                                }
                            ],
                        },
                    },
                )
            )
        return self

    def __exit__(
        self,
        _exc_type: type[BaseException] | None,
        _exc: BaseException | None,
        _traceback: TracebackType | None,
    ) -> None:
        self.stopped = True


class SlowInput:
    def __init__(self, lines: list[str], delay: float) -> None:
        self._lines = lines
        self._delay = delay

    def __iter__(self) -> SlowInput:
        return self

    def __next__(self) -> str:
        if not self._lines:
            raise StopIteration
        if self._delay:
            threading.Event().wait(self._delay)
            self._delay = 0.0
        return self._lines.pop(0)


class InterruptingInput:
    def __iter__(self) -> InterruptingInput:
        return self

    def __next__(self) -> str:
        raise KeyboardInterrupt


def test_full_session_with_fake_players_and_typed_input(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorder = FakeRecorder
    monkeypatch.setattr(command, "PlayerRecorder", recorder)
    stdout = io.StringIO()

    code = command.main(
        ["--host", "192.0.2.10"],
        stdin=io.StringIO("Netflix from phone\n\nq\nignored\n"),
        stdout=stdout,
        home=tmp_path,
    )

    assert code == 0
    output = stdout.getvalue()
    assert "Found player: Living Room" in output
    assert "The Last Lighthouse" in output
    assert "Netflix from phone" in output
    files = list((tmp_path / "onesheet-probe").glob("onesheet-probe-*.jsonl"))
    assert len(files) == 1
    assert str(files[0].resolve()) in output
    assert "watched" in output
    assert "devices" in output
    entries = read_recording(files[0])
    assert [entry.kind for entry in entries] == [
        Kind.START,
        Kind.PLAYER,
        Kind.MESSAGE,
        Kind.MESSAGE,
        Kind.NOTE,
    ]
    assert entries[-1].data == {"text": "Netflix from phone"}
    assert entries[0].data.keys() == {"version", "python", "system"}


def test_host_addresses_are_passed_to_recorder(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created: list[FakeRecorder] = []

    class CapturingRecorder(FakeRecorder):
        def __init__(
            self,
            record: Callable[[Entry], None],
            addresses: list[str] | None = None,
        ) -> None:
            super().__init__(record, addresses)
            created.append(self)

    monkeypatch.setattr(command, "PlayerRecorder", CapturingRecorder)
    command.main(
        ["--host", "192.0.2.10", "192.0.2.11"],
        stdin=io.StringIO("q\n"),
        stdout=io.StringIO(),
        home=tmp_path,
    )

    assert created[0].addresses == ["192.0.2.10", "192.0.2.11"]
    assert created[0].stopped


def test_stops_on_q_and_ignores_remaining_input(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(command, "PlayerRecorder", FakeRecorder)
    stdout = io.StringIO()

    command.main(
        [],
        stdin=io.StringIO("first\nq\nsecond\n"),
        stdout=stdout,
        home=tmp_path,
    )

    path = next((tmp_path / "onesheet-probe").glob("*.jsonl"))
    notes = [entry.data["text"] for entry in read_recording(path) if entry.kind is Kind.NOTE]
    assert notes == ["first"]
    assert "Recording saved to:" in stdout.getvalue()


def test_stops_on_end_of_input(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(command, "PlayerRecorder", FakeRecorder)
    stdout = io.StringIO()

    code = command.main([], stdin=io.StringIO("only note\n"), stdout=stdout, home=tmp_path)

    assert code == 0
    assert "Recording saved to:" in stdout.getvalue()


def test_stops_on_ctrl_c(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(command, "PlayerRecorder", FakeRecorder)
    stdout = io.StringIO()

    code = command.main([], stdin=InterruptingInput(), stdout=stdout, home=tmp_path)

    assert code == 0
    assert "Recording saved to:" in stdout.getvalue()
    path = next((tmp_path / "onesheet-probe").glob("*.jsonl"))
    assert read_recording(path)[0].kind is Kind.START


def test_no_player_message_appears_without_waiting_fifteen_seconds(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class QuietRecorder(FakeRecorder):
        record_players = False

    monkeypatch.setattr(command, "PlayerRecorder", QuietRecorder)
    monkeypatch.setattr(command, "NO_PLAYER_MESSAGE_SECONDS", 0.01)
    stdout = io.StringIO()

    command.main(
        [],
        stdin=SlowInput(["\n", "q\n"], delay=0.15),
        stdout=stdout,
        home=tmp_path,
    )

    assert "--host" in stdout.getvalue()
    assert "Recording saved to:" in stdout.getvalue()


def test_sanitize_command_writes_safe_copy(tmp_path: Path) -> None:
    input_path = tmp_path / "input.jsonl"
    output_path = tmp_path / "output.jsonl"
    with RecordingWriter(input_path) as writer:
        writer.write(
            make_entry(
                Kind.PLAYER,
                PLAYER_ONE,
                {
                    "name": "Living Room",
                    "model": "Made",
                    "manufacturer": "Inv",
                    "cast_type": "cast",
                },
            )
        )
        writer.write(make_entry(Kind.NOTE, None, {"text": "Netflix from phone"}))
    stdout = io.StringIO()

    code = command.main(["sanitize", str(input_path), str(output_path)], stdout=stdout)

    assert code == 0
    assert output_path.exists()
    output_entries = read_recording(output_path)
    assert output_entries[0].player == "00000000-0000-0000-0000-000000000001"
    assert output_entries[0].data["name"] == "text-1"
    assert output_entries[1].data["text"] == "text-2"
    assert str(output_path.resolve()) in stdout.getvalue()


def test_sanitize_command_refuses_to_overwrite(tmp_path: Path) -> None:
    input_path = tmp_path / "input.jsonl"
    output_path = tmp_path / "output.jsonl"
    with RecordingWriter(input_path) as writer:
        writer.write(make_entry(Kind.NOTE, None, {"text": "note"}))
    output_path.write_text("keep me", encoding="utf-8")
    stdout = io.StringIO()

    code = command.main(["sanitize", str(input_path), str(output_path)], stdout=stdout)

    assert code == 1
    assert output_path.read_text(encoding="utf-8") == "keep me"
    assert "Refusing to overwrite" in stdout.getvalue()
