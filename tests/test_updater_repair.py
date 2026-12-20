"""Tests for the repair script left by an interrupted update."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from installer_helpers import bash_path
from updater_archive import NEW, OLD
from updater_helpers import make_updater


class PowerCut(BaseException):
    """Stop the updater right after it moves the current link."""


def test_the_repair_script_uses_the_old_python_even_when_the_new_python_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    updater, _world, links, fixture, _clock, _client = make_updater(tmp_path)
    original = links.set_current

    def cut(target: Path) -> None:
        original(target)
        raise PowerCut

    monkeypatch.setattr(links, "set_current", cut)
    with pytest.raises(PowerCut):
        updater.run()
    repair = fixture["install_root"] / "repair-update"
    assert repair.is_file()
    assert (fixture["versions"] / OLD / "bin" / "python").as_posix() in repair.read_text(
        encoding="utf-8"
    )
    old_python = fixture["versions"] / OLD / "bin" / "python"
    old_python.parent.mkdir(parents=True, exist_ok=True)
    old_python.write_text(
        '#!/bin/sh\nprintf "%s\\n" "$*" > "${0%/*}/old-called"\n',
        encoding="utf-8",
        newline="\n",
    )
    old_python.chmod(0o755)
    new_python = fixture["versions"] / NEW / "bin" / "python"
    new_python.parent.mkdir(parents=True, exist_ok=True)
    new_python.write_text(
        '#!/bin/sh\necho failed > "${0%/*}/new-called"\nexit 1\n',
        encoding="utf-8",
        newline="\n",
    )
    new_python.chmod(0o755)
    result = subprocess.run(
        [bash_path(), str(repair)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert result.returncode == 0, result.stderr
    old_called = old_python.parent / "old-called"
    assert old_called.read_text(encoding="utf-8").strip() == "-m onesheet.updater --recover"
    assert not (new_python.parent / "new-called").exists()
