"""Tests for single definitions and secret-free report inputs after review cleanup."""

from __future__ import annotations

import dataclasses
from pathlib import Path
from types import ModuleType

from onesheet import diagnostics, engine, players
from onesheet.diagnostics import ReportContext


def _source(module: ModuleType) -> str:
    path = module.__file__
    assert path is not None
    return Path(path).read_text(encoding="utf-8")


def test_connected_statuses_and_unknown_player_name_have_single_definitions() -> None:
    assert vars(engine)["CONNECTED_STATUSES"] is players.CONNECTED_STATUSES
    assert vars(engine)["UNKNOWN_PLAYER_NAME"] == players.UNKNOWN_PLAYER_NAME
    assert vars(diagnostics)["UNKNOWN_PLAYER_NAME"] == players.UNKNOWN_PLAYER_NAME
    assert "CONNECTED_STATUSES =" not in _source(engine)
    assert "UNKNOWN_PLAYER_NAME =" not in _source(engine)
    assert "UNKNOWN_PLAYER_NAME =" not in _source(diagnostics)


def test_report_context_does_not_receive_secrets() -> None:
    names = {field.name for field in dataclasses.fields(ReportContext)}
    assert "token" not in names
    assert "pin" not in names


def test_the_made_up_pi_commands_keep_only_flock_in_python() -> None:
    tests = Path(__file__).resolve().parent
    assert not (tests / "fake_pi_actions.py").exists()
    state = (tests / "fake_pi_state.py").read_text(encoding="utf-8")
    overrides = (tests / "fake_pi_overrides.py").read_text(encoding="utf-8")
    assert "DRIVE_LENGTH =" not in state
    assert "VARIABLE_KEYS =" not in state
    assert "DRIVE_LENGTH =" in overrides
    assert "VARIABLE_KEYS =" in overrides
    command = (tests / "fake_pi_command.py").read_text(encoding="utf-8")
    assert 'HANDLERS = {"flock": command_flock}' in command
