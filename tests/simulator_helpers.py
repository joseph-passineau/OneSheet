"""Shared helpers for running the simulator command in tests."""

from __future__ import annotations

import io
from typing import Any

import pytest
from web_app_helpers import free_port

from onesheet.simulator import command as simulator_command


class ReturningServer:
    exit_code = 0

    def run(self) -> None:
        pass


def run_simulator(
    monkeypatch: pytest.MonkeyPatch,
    argv: list[str],
    env: dict[str, str] | None = None,
) -> tuple[int, str, Any]:
    """Run the simulator and return its code, output and built app."""
    captured: list[Any] = []

    def create_server(app: Any, _host: str, _port: int) -> ReturningServer:
        captured.append(app)
        return ReturningServer()

    monkeypatch.setattr(simulator_command, "create_server", create_server)
    output = io.StringIO()
    code = simulator_command.main(
        ["--port", str(free_port()), *argv],
        env={} if env is None else env,
        stdout=output,
    )
    return code, output.getvalue(), captured[-1]
