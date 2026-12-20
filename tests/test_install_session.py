"""Tests for waiting on pi's desktop session in the ARM container."""

from __future__ import annotations

import importlib
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

ROOT = Path(__file__).resolve().parent.parent
INSTALL_FOLDER = ROOT / "tests" / "install"
IMAGE_SYSTEM = INSTALL_FOLDER / "image_system.py"
DESKTOP_SESSION = INSTALL_FOLDER / "desktop_session.py"
RUN = INSTALL_FOLDER / "run.py"
EXPECTED_STARTS = 3
EXPECTED_PROBES = 2


def _modules(monkeypatch: pytest.MonkeyPatch) -> tuple[Any, Any]:
    monkeypatch.syspath_prepend(str(INSTALL_FOLDER))
    image_system = cast(Any, importlib.import_module("image_system"))
    desktop_session = cast(Any, importlib.import_module("desktop_session"))
    return image_system, desktop_session


def test_waiting_for_the_desktop_session_checks_both_user_sockets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    image_system, desktop_session = _modules(monkeypatch)
    machine = image_system.Machine(tmp_path / "rootfs")
    machine.process = SimpleNamespace(poll=lambda: None)
    calls: list[list[str]] = []
    codes = [1, 0]

    def fake_container_run(_name: str, argv: list[str], **_kwargs: Any) -> SimpleNamespace:
        calls.append(argv)
        return SimpleNamespace(returncode=codes.pop(0), stdout="", stderr="")

    monkeypatch.setattr(image_system, "container_run", fake_container_run)
    ticks = iter([0.0, 0.0, 1.0])
    monkeypatch.setattr(desktop_session.time, "monotonic", lambda: next(ticks))
    sleeps: list[float] = []
    monkeypatch.setattr(desktop_session.time, "sleep", sleeps.append)
    machine.wait_for_desktop_session()
    assert calls[0][:2] == ["/bin/sh", "-c"]
    assert "/run/user/1000/bus" in calls[0][2]
    assert "/run/user/1000/wayland-0" in calls[0][2]
    assert len(calls) == EXPECTED_PROBES
    assert sleeps == [1.0]


def test_a_missing_desktop_session_prints_lightdm_details_and_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    image_system, desktop_session = _modules(monkeypatch)
    machine = image_system.Machine(tmp_path / "rootfs")
    machine.process = SimpleNamespace(poll=lambda: None)
    calls: list[list[str]] = []

    def fake_container_run(_name: str, argv: list[str], **_kwargs: Any) -> SimpleNamespace:
        calls.append(argv)
        if argv[0] == "/bin/sh":
            return SimpleNamespace(returncode=1, stdout="", stderr="")
        return SimpleNamespace(
            returncode=0,
            stdout=f"output for {argv[0]}",
            stderr=f"stderr for {argv[0]}",
        )

    monkeypatch.setattr(image_system, "container_run", fake_container_run)
    ticks = iter([0.0, 0.0, 121.0])
    monkeypatch.setattr(desktop_session.time, "monotonic", lambda: next(ticks))
    monkeypatch.setattr(desktop_session.time, "sleep", lambda _seconds: None)
    with pytest.raises(RuntimeError, match=re.escape("The desktop session of pi did not start")):
        machine.wait_for_desktop_session()
    output = capsys.readouterr().out
    assert calls[1:] == [
        ["systemctl", "status", "lightdm"],
        ["loginctl", "list-sessions"],
        ["loginctl", "show-seat", "seat0"],
        ["journalctl", "-b", "-u", "lightdm", "--no-pager"],
    ]
    assert "systemctl status lightdm" in output
    assert "loginctl list-sessions" in output
    assert "loginctl show-seat seat0" in output
    assert "journalctl -b -u lightdm --no-pager" in output
    assert "output for systemctl" in output
    assert "stderr for systemctl" in output


def test_the_arm_lightdm_config_disables_the_graphical_seat_check() -> None:
    source = IMAGE_SYSTEM.read_text(encoding="utf-8")
    assert '"[LightDM]\\nlogind-check-graphical=false\\n\\n"' in source
    assert '"[Seat:*]\\nautologin-user=pi' in source
    assert source.index('"[LightDM]') < source.index('"[Seat:*]')


def test_the_arm_runner_waits_for_the_desktop_session_after_each_start() -> None:
    run_text = RUN.read_text(encoding="utf-8")
    starts = run_text.count("machine.start()")
    assert starts == EXPECTED_STARTS
    assert starts == run_text.count("_wait_for_desktop_session(machine)")
    assert 'step("Wait for pi\'s desktop session")' in run_text
    sources = "\n".join(
        path.read_text(encoding="utf-8") for path in (IMAGE_SYSTEM, DESKTOP_SESSION, RUN)
    )
    assert "user@1000.service" not in sources
    assert "enable-linger" not in sources
