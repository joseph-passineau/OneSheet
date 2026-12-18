"""Tests for command review fixes."""

from __future__ import annotations

import io
from collections.abc import Callable
from pathlib import Path

import pytest

from onesheet.probe import command
from onesheet.probe.recording import Entry


class NetworkErrorRecorder:
    def __init__(self, record: Callable[[Entry], None], addresses: list[str] | None = None) -> None:
        self.record = record
        self.addresses = addresses

    def __enter__(self) -> NetworkErrorRecorder:
        raise OSError("network unavailable")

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
