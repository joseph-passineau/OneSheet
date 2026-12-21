"""Tests for starting, stopping and terminating the ARM test container."""

from __future__ import annotations

import importlib
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

ROOT = Path(__file__).resolve().parent.parent
INSTALL_FOLDER = ROOT / "tests" / "install"


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class FakeProcess:
    def __init__(self, polls: list[int | None]) -> None:
        self.polls = list(polls)
        self.wait_timeout: float | None = None

    def poll(self) -> int | None:
        if len(self.polls) > 1:
            return self.polls.pop(0)
        return self.polls[0]

    def wait(self, timeout: float | None = None) -> int:
        self.wait_timeout = timeout
        return 0


def _modules(monkeypatch: pytest.MonkeyPatch) -> tuple[Any, Any]:
    monkeypatch.syspath_prepend(str(INSTALL_FOLDER))
    image_system = cast(Any, importlib.import_module("image_system"))
    machine_control = cast(Any, importlib.import_module("machine_control"))
    return image_system, machine_control


def _use_clock(monkeypatch: pytest.MonkeyPatch, machine_control: Any) -> FakeClock:
    clock = FakeClock()
    monkeypatch.setattr(machine_control.time, "monotonic", clock.monotonic)
    monkeypatch.setattr(machine_control.time, "sleep", clock.sleep)
    return clock


def _machinectl_run(show_codes: list[int], calls: list[list[str]]) -> Any:
    def run(command: list[str], **_kwargs: Any) -> SimpleNamespace:
        calls.append(list(command))
        code = show_codes.pop(0) if command[:2] == ["machinectl", "show"] else 0
        return SimpleNamespace(returncode=code, stdout="", stderr="")

    return run


def test_waiting_for_the_container_waits_for_the_process_and_registration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _image_system, machine_control = _modules(monkeypatch)
    clock = _use_clock(monkeypatch, machine_control)
    calls: list[list[str]] = []
    monkeypatch.setattr(machine_control.subprocess, "run", _machinectl_run([0, 1], calls))
    process = FakeProcess([None, 0])
    machine_control.wait_until_stopped("onesheet-test", process)
    assert calls == [
        ["machinectl", "show", "onesheet-test"],
        ["machinectl", "show", "onesheet-test"],
    ]
    assert clock.sleeps == [1.0, 1.0]


def test_waiting_for_the_container_times_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _image_system, machine_control = _modules(monkeypatch)
    clock = _use_clock(monkeypatch, machine_control)
    calls: list[list[str]] = []
    monkeypatch.setattr(
        machine_control.subprocess,
        "run",
        _machinectl_run([0] * 60, calls),
    )
    with pytest.raises(RuntimeError, match="did not stop"):
        machine_control.wait_until_stopped("onesheet-test", FakeProcess([0]))
    assert clock.now == machine_control.STOP_TIMEOUT


def test_power_cut_terminates_the_container_and_waits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    image_system, machine_control = _modules(monkeypatch)
    clock = _use_clock(monkeypatch, machine_control)
    calls: list[list[str]] = []
    monkeypatch.setattr(machine_control.subprocess, "run", _machinectl_run([0, 1], calls))
    machine = image_system.Machine(tmp_path / "rootfs")
    machine.process = FakeProcess([0])
    machine.kill_hard()
    assert calls == [
        ["machinectl", "terminate", "onesheet-test"],
        ["machinectl", "show", "onesheet-test"],
        ["machinectl", "show", "onesheet-test"],
    ]
    assert machine.process is None
    assert clock.sleeps == [1.0, 2.0]


def test_stop_waits_for_the_machine_to_disappear(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    image_system, machine_control = _modules(monkeypatch)
    clock = _use_clock(monkeypatch, machine_control)
    calls: list[list[str]] = []
    monkeypatch.setattr(machine_control.subprocess, "run", _machinectl_run([0, 1], calls))
    machine = image_system.Machine(tmp_path / "rootfs")
    process = FakeProcess([0])
    machine.process = process
    machine.stop()
    assert calls == [
        ["machinectl", "poweroff", "onesheet-test"],
        ["machinectl", "show", "onesheet-test"],
        ["machinectl", "show", "onesheet-test"],
    ]
    assert process.wait_timeout == machine_control.STOP_TIMEOUT
    assert machine.process is None
    assert clock.sleeps == [1.0, 2.0]


def test_start_refuses_when_the_machine_is_still_registered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    image_system, machine_control = _modules(monkeypatch)
    calls: list[list[str]] = []
    monkeypatch.setattr(machine_control.subprocess, "run", _machinectl_run([0], calls))

    def forbidden_popen(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("systemd-nspawn must not start")

    monkeypatch.setattr(image_system.subprocess, "Popen", forbidden_popen)
    machine = image_system.Machine(tmp_path / "rootfs")
    with pytest.raises(RuntimeError, match="still registered"):
        machine.start()
    assert calls == [["machinectl", "show", "onesheet-test"]]


def test_start_prints_nspawn_log_when_systemd_nspawn_ends(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    image_system, machine_control = _modules(monkeypatch)
    calls: list[list[str]] = []
    monkeypatch.setattr(machine_control.subprocess, "run", _machinectl_run([1], calls))

    class Exited:
        def poll(self) -> int:
            return 1

    def fake_popen(_command: list[str], **kwargs: Any) -> Exited:
        kwargs["stdout"].write("nspawn failure details\n")
        kwargs["stdout"].flush()
        return Exited()

    monkeypatch.setattr(image_system.subprocess, "Popen", fake_popen)
    machine = image_system.Machine(tmp_path / "rootfs")
    with pytest.raises(RuntimeError, match="systemd-nspawn stopped") as caught:
        machine.start()
    assert "nspawn failure details" in str(caught.value)
