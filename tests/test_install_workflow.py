"""Tests for the ARM install workflow and its test files."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INSTALL_FOLDER = ROOT / "tests" / "install"
WORKFLOW = ROOT / ".github" / "workflows" / "install.yml"
ACTION_USE = re.compile(r"uses:\s*([^\s@]+)@([0-9a-f]{40})\b")


def test_the_image_version_is_written_in_one_place() -> None:
    values: dict[str, str] = {}
    for line in (INSTALL_FOLDER / "image.env").read_text(encoding="utf-8").splitlines():
        if line and "=" in line:
            key, value = line.split("=", 1)
            values[key] = value
    version = values["RASPIOS_VERSION"]
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", version)
    assert re.fullmatch(r"[0-9a-f]{64}", values["RASPIOS_SHA256"])
    mentions = 0
    for path in [WORKFLOW, *INSTALL_FOLDER.glob("*")]:
        if path.is_file():
            mentions += path.read_text(encoding="utf-8", errors="ignore").count(version)
    assert mentions == 1


def test_the_workflow_runs_on_the_named_changes_and_by_hand() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "runs-on: ubuntu-24.04-arm" in text
    for path in (
        "packaging/**",
        "site/install.sh",
        "src/onesheet/updater.py",
        "src/onesheet/update_*.py",
        "src/onesheet/updates.py",
        "uv.lock",
    ):
        assert path in text
    assert "workflow_call:" in text
    assert "workflow_dispatch:" in text
    assert "actions/cache@" in text
    assert "actions/upload-artifact@" in text
    assert "artifacts/" in text
    assert "if: always()" in text
    assert "contents: read" in text
    assert "contents: write" not in text


def test_every_action_in_the_install_workflow_is_pinned() -> None:
    lines = WORKFLOW.read_text(encoding="utf-8").splitlines()
    uses = [line.strip() for line in lines if "uses:" in line]
    assert uses
    for line in uses:
        assert ACTION_USE.search(line), line


def test_the_install_test_scripts_are_valid_python() -> None:
    scripts = sorted(INSTALL_FOLDER.glob("*.py"))
    assert scripts
    for path in scripts:
        source = path.read_text(encoding="utf-8")
        compile(source, str(path), "exec")
