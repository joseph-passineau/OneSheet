"""Command line interface for the probe."""

from __future__ import annotations

import argparse
import platform
import sys
import threading
from collections.abc import Iterable, Sequence
from contextlib import ExitStack
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import TextIO

from onesheet.probe.discovery import PlayerRecorder
from onesheet.probe.recording import Entry, Kind, RecordingWriter, read_recording
from onesheet.probe.sanitizer import sanitize
from onesheet.probe.summary import format_summary, summarize

RECORDING_FOLDER_NAME = "onesheet-probe"
NO_PLAYER_MESSAGE_SECONDS = 15.0
REVEAL_REMINDER = (
    "This file contains what you watched and the names of your devices. "
    "Send it privately, never through GitHub."
)
NETWORK_ERROR_MESSAGE = (
    "Could not use the network. Check that this computer is connected, then try again."
)
NOTE_SAVE_ERROR_MESSAGE = "Could not save the note. Check that the disk is not full."


def write_line(stream: TextIO, text: str) -> None:
    """Write one line to the given text stream."""
    stream.write(f"{text}\n")
    stream.flush()


def _package_version() -> str:
    try:
        return version("onesheet")
    except PackageNotFoundError:
        return "unknown"


def _start_entry() -> Entry:
    return Entry(
        time=datetime.now(UTC),
        kind=Kind.START,
        player=None,
        data={
            "version": _package_version(),
            "python": platform.python_version(),
            "system": platform.platform(),
        },
    )


def _recording_path(home: Path) -> Path:
    folder = home / RECORDING_FOLDER_NAME
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y-%m-%d-%H-%M-%S")
    return folder / f"onesheet-probe-{stamp}.jsonl"


class _ProbeSession:
    def __init__(self, writer: RecordingWriter, stdout: TextIO) -> None:
        self._writer = writer
        self._stdout = stdout
        self._lock = threading.Lock()
        self._players: set[str] = set()
        self._stopping = False

    def record(self, entry: Entry) -> None:
        self._writer.write(entry)
        if entry.kind is Kind.PLAYER and entry.player is not None:
            self._announce_player(entry)

    def _announce_player(self, entry: Entry) -> None:
        assert entry.player is not None
        with self._lock:
            if entry.player in self._players:
                return
            self._players.add(entry.player)
            name = entry.data.get("name")
            label = f"{name} ({entry.player})" if name else entry.player
            write_line(self._stdout, f"Found player: {label}")

    def add_note(self, text: str) -> None:
        try:
            self.record(
                Entry(
                    time=datetime.now(UTC),
                    kind=Kind.NOTE,
                    player=None,
                    data={"text": text},
                )
            )
        except OSError:
            write_line(self._stdout, NOTE_SAVE_ERROR_MESSAGE)

    def suggest_hosts_if_none(self) -> None:
        with self._lock:
            if self._stopping or self._players:
                return
            write_line(
                self._stdout,
                "No player found yet. If discovery is blocked, try --host ADDRESS.",
            )

    def stop(self) -> None:
        with self._lock:
            self._stopping = True


def _read_notes(stdin: Iterable[str], session: _ProbeSession) -> None:
    try:
        for line in stdin:
            text = line.strip()
            if not text:
                continue
            if text.lower() == "q":
                break
            session.add_note(text)
    except KeyboardInterrupt:
        pass


def _run_probe_session(
    hosts: list[str] | None,
    stdin: Iterable[str],
    stdout: TextIO,
    home: Path,
) -> int:
    path = _recording_path(home)
    with RecordingWriter(path) as writer:
        session = _ProbeSession(writer, stdout)
        writer.write(_start_entry())
        stack = ExitStack()
        try:
            stack.enter_context(PlayerRecorder(session.record, addresses=hosts))
        except OSError:
            write_line(stdout, NETWORK_ERROR_MESSAGE)
            return 1
        timer: threading.Timer | None = None
        try:
            timer = threading.Timer(
                NO_PLAYER_MESSAGE_SECONDS,
                session.suggest_hosts_if_none,
            )
            timer.daemon = True
            timer.start()
            write_line(
                stdout,
                'Type what you are about to do (such as "Netflix from phone"), '
                "then press Enter. Type q to stop.",
            )
            _read_notes(stdin, session)
        finally:
            session.stop()
            if timer is not None:
                timer.cancel()
            stack.close()
    write_line(stdout, f"Recording saved to: {path.resolve()}")
    write_line(stdout, "")
    entries = read_recording(path)
    write_line(stdout, format_summary(summarize(entries)))
    write_line(stdout, REVEAL_REMINDER)
    return 0


def _run_sanitize_command(input_path: Path, output_path: Path, stdout: TextIO) -> int:
    if output_path.exists():
        write_line(stdout, f"Refusing to overwrite existing file: {output_path}")
        return 1
    try:
        entries = sanitize(read_recording(input_path))
    except FileNotFoundError:
        write_line(stdout, f"Could not find the input file: {input_path}")
        return 1
    with RecordingWriter(output_path) as writer:
        for entry in entries:
            writer.write(entry)
    write_line(stdout, f"Wrote sanitized recording to {output_path.resolve()}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the command line parser."""
    parser = argparse.ArgumentParser(
        prog="python -m onesheet.probe",
        description="Record what Cast players report.",
    )
    parser.add_argument(
        "--host",
        dest="hosts",
        action="extend",
        nargs="+",
        metavar="ADDRESS",
        help="player address to try when network discovery is blocked",
    )
    subparsers = parser.add_subparsers(dest="command")
    sanitize_parser = subparsers.add_parser(
        "sanitize",
        help="write a sanitized copy of a recording",
    )
    sanitize_parser.add_argument("input", type=Path, metavar="INPUT")
    sanitize_parser.add_argument("output", type=Path, metavar="OUTPUT")
    return parser


def main(
    argv: Sequence[str] | None = None,
    stdin: Iterable[str] | None = None,
    stdout: TextIO | None = None,
    home: Path | None = None,
) -> int:
    """Run the probe command and return its exit code."""
    args = build_parser().parse_args(argv)
    output_stream = sys.stdout if stdout is None else stdout
    if args.command == "sanitize":
        return _run_sanitize_command(args.input, args.output, output_stream)
    input_stream = sys.stdin if stdin is None else stdin
    home_folder = Path.home() if home is None else home
    return _run_probe_session(args.hosts, input_stream, output_stream, home_folder)
