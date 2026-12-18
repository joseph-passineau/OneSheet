"""Tests for the simulator command's port and recording errors."""

from __future__ import annotations

import io
import socket
from pathlib import Path

import pytest

from onesheet.simulator import command as simulator_command
from onesheet.web.server import PORT_IN_USE_MESSAGE


def test_simulator_reports_a_port_in_use_in_one_sentence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    blocker.bind((simulator_command.DEFAULT_HOST, 0))
    blocker.listen(1)
    port = int(blocker.getsockname()[1])
    monkeypatch.setattr(
        simulator_command,
        "create_server",
        lambda *_args: pytest.fail("should not create a server"),
    )
    try:
        output = io.StringIO()
        code = simulator_command.main(["--port", str(port)], env={}, stdout=output)
    finally:
        blocker.close()
    assert code == 1
    assert output.getvalue().strip() == PORT_IN_USE_MESSAGE.format(port=port)


def test_simulator_reports_a_recording_folder_without_a_traceback(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        simulator_command,
        "create_server",
        lambda *_args: pytest.fail("should not create a server"),
    )
    output = io.StringIO()
    code = simulator_command.main(["--recording", str(tmp_path)], env={}, stdout=output)
    assert code == 1
    assert output.getvalue().strip() == (
        simulator_command.RECORDING_READ_ERROR.format(path=tmp_path)
    )
