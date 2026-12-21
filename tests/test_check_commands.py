"""Tests for the checks themselves."""

from __future__ import annotations

from pathlib import Path

from tools.check import CHECKS

ROOT = Path(__file__).resolve().parent.parent


def test_types_are_checked_for_linux_as_well_as_the_current_system() -> None:
    linux = [
        command for command in CHECKS.values() if "--platform" in command and "linux" in command
    ]
    assert any("mypy" in command for command in linux)
    kiosk = (ROOT / "tests" / "test_kiosk.py").read_text(encoding="utf-8")
    assert 'sys.platform == "win32"' in kiosk
