"""Tests for disk usage reporting and cleanup in the ARM test runner."""

from __future__ import annotations

import importlib
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

ROOT = Path(__file__).resolve().parent.parent
INSTALL_FOLDER = ROOT / "tests" / "install"
RUN = INSTALL_FOLDER / "run.py"
SCENARIOS = INSTALL_FOLDER / "arm_scenarios.py"
EXPECTED_PHASES = 3
HOST_DF = "Filesystem Size Used Avail Use% Mounted on\n/dev/sda1 14G 9G 5G 64% /\n"
CARD_DF = "Filesystem Size Used Avail Use% Mounted on\n/dev/loop0p2 4.9G 4.1G 800M 84% /\n"
DU_OUTPUT = "1.2G /opt/onesheet-test\n200M /home/pi/.cache\n100M /home/pi/.local/share/onesheet\n"


class FakeProcess:
    def __init__(self, returncode: int | None = None) -> None:
        self.returncode = returncode

    def poll(self) -> int | None:
        return self.returncode


class FakeMachine:
    def __init__(self, responses: list[str] | None = None) -> None:
        self.process = FakeProcess()
        self.commands: list[list[str]] = []
        self.responses = list(responses or [])

    def run(self, argv: list[str], *, timeout: float = 300.0) -> str:
        del timeout
        self.commands.append(list(argv))
        return self.responses.pop(0) if self.responses else ""


def _module(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.syspath_prepend(str(INSTALL_FOLDER))
    return cast(Any, importlib.import_module("disk_usage"))


def _host_df(monkeypatch: pytest.MonkeyPatch, disk_usage: Any) -> list[list[str]]:
    calls: list[list[str]] = []

    def run(command: list[str], **_kwargs: Any) -> SimpleNamespace:
        calls.append(list(command))
        return SimpleNamespace(returncode=0, stdout=HOST_DF, stderr="")

    monkeypatch.setattr(disk_usage.subprocess, "run", run)
    return calls


def test_each_step_prints_the_card_and_runner_disk_usage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    disk_usage = _module(monkeypatch)
    host_calls = _host_df(monkeypatch, disk_usage)
    machine = FakeMachine([CARD_DF])
    tracker = disk_usage.DiskUsage(tmp_path)
    tracker.machine = machine
    tracker.step("prepare the image")
    output = capsys.readouterr().out
    assert machine.commands == [["/bin/sh", "-c", "df -h /"]]
    assert host_calls == [["df", "-h", str(tmp_path)]]
    assert "Inside container (df -h /):" in output
    assert "4.9G 4.1G 800M 84% /" in output
    assert "Runner work folder (df -h" in output
    assert "14G 9G 5G 64% /" in output


def test_build_usage_is_reported_and_caches_are_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    disk_usage = _module(monkeypatch)
    _host_df(monkeypatch, disk_usage)
    machine = FakeMachine([DU_OUTPUT])
    tracker = disk_usage.DiskUsage(tmp_path)
    tracker.machine = machine
    tracker.after_build()
    output = capsys.readouterr().out
    assert "du -sh after build:" in output
    assert "200M /home/pi/.cache" in output
    assert machine.commands[0] == ["/bin/sh", "-c", disk_usage.DU_COMMAND]
    cleanup = machine.commands[1]
    assert cleanup[:2] == ["/bin/sh", "-c"]
    for path in (
        "/root/.cache/uv",
        "/root/.cache/pip",
        "/home/pi/.cache/uv",
        "/home/pi/.cache/pip",
    ):
        assert path in cleanup[2]
    assert "/opt/onesheet-test/repos" not in cleanup[2]
    assert "/opt/onesheet-test/releases" not in cleanup[2]


def test_cleanup_paths_are_not_used_by_the_scenarios_or_runner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    disk_usage = _module(monkeypatch)
    scenario_text = SCENARIOS.read_text(encoding="utf-8")
    run_text = RUN.read_text(encoding="utf-8")
    for path in disk_usage.CLEANUP_PATHS:
        assert path not in scenario_text
        assert path not in run_text
        # The scenarios build paths in pieces, such as TEST_ROOT / "repos".
        assert f'"{Path(path).name}"' not in scenario_text, path


def test_each_phase_reports_du_usage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    disk_usage = _module(monkeypatch)
    machine = FakeMachine([DU_OUTPUT])
    tracker = disk_usage.DiskUsage(tmp_path)
    tracker.machine = machine
    tracker.after_phase("install")
    output = capsys.readouterr().out
    assert machine.commands == [["/bin/sh", "-c", disk_usage.DU_COMMAND]]
    assert "du -sh after install:" in output
    assert "1.2G /opt/onesheet-test" in output


def test_a_phase_stops_when_the_card_is_too_small(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    disk_usage = _module(monkeypatch)
    _host_df(monkeypatch, disk_usage)
    too_small = (
        "Filesystem 1024-blocks Used Available Capacity Mounted on\n"
        "/dev/loop0p2 5000000 4500000 500000 90% /\n"
    )
    machine = FakeMachine([CARD_DF, DU_OUTPUT, too_small])
    tracker = disk_usage.DiskUsage(tmp_path)
    tracker.machine = machine
    tracker.step("Run the install phase")
    tracker.after_phase("build")
    with pytest.raises(RuntimeError) as caught:
        tracker.before_phase()
    message = str(caught.value)
    assert "The test card is too small" in message
    assert "Inside container (df -h /)" in message
    assert "du -sh after build" in message
    assert "Available: 500000 KB" in message
    assert "Card free space before phase: 500000 KB" in capsys.readouterr().out


def test_a_phase_continues_when_the_card_has_enough_space(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    disk_usage = _module(monkeypatch)
    enough = (
        "Filesystem 1024-blocks Used Available Capacity Mounted on\n"
        f"/dev/loop0p2 5000000 3427136 {disk_usage.MIN_FREE_KB} 69% /\n"
    )
    machine = FakeMachine([enough])
    tracker = disk_usage.DiskUsage(tmp_path)
    tracker.machine = machine
    tracker.before_phase()


def test_the_runner_reports_disk_usage_cleans_and_checks_each_phase() -> None:
    run_text = RUN.read_text(encoding="utf-8")
    assert run_text.index('disk.step("Build the release archives")') < run_text.index(
        "disk.after_build()"
    )
    assert run_text.index("disk.after_build()") < run_text.index(
        'disk.step("Start the fake origin")'
    )
    assert run_text.count("disk.before_phase()") == EXPECTED_PHASES
    assert run_text.count("disk.after_phase(") == EXPECTED_PHASES
    for phase in ("install", "after-boot", "after-power-cut"):
        assert f'disk.after_phase("{phase}")' in run_text
    assert "from arm_log import step" not in run_text
