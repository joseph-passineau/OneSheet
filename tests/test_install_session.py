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
EXPECTED_RESTARTS = EXPECTED_STARTS - 1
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


def test_the_arm_image_masks_lightdm_and_removes_its_test_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _image_system, desktop_session = _modules(monkeypatch)
    calls: list[tuple[Path, str]] = []

    def fake_symlink(self: Path, target: str) -> None:
        calls.append((self, target))
        self.write_text(target, encoding="utf-8")

    monkeypatch.setattr(Path, "symlink_to", fake_symlink)
    desktop_session.mask_service(tmp_path, "lightdm.service")
    link = tmp_path / "etc" / "systemd" / "system" / "lightdm.service"
    assert calls == [(link, "/dev/null")]
    source = IMAGE_SYSTEM.read_text(encoding="utf-8")
    assert "50-onesheet-test.conf" not in source
    assert 'mask_service(root, "lightdm.service")' in source
    assert "autologin-user" not in source


def test_the_arm_user_setup_runs_userconf_and_requires_uid_1000(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    image_system, desktop_session = _modules(monkeypatch)
    calls: list[tuple[str, list[str]]] = []

    def fake_container_run(name: str, argv: list[str], **_kwargs: Any) -> Any:
        calls.append((name, argv))
        stdout = "1000\n" if argv == ["id", "-u", "pi"] else ""
        return SimpleNamespace(returncode=0, stdout=stdout, stderr="")

    desktop_session.set_up_user(image_system.MACHINE, "hash-line", fake_container_run)
    assert calls == [
        (
            image_system.MACHINE,
            ["/usr/lib/userconf-pi/userconf", "pi", "hash-line"],
        ),
        (image_system.MACHINE, ["id", "-u", "pi"]),
    ]


def test_the_arm_user_setup_fails_when_pi_is_not_uid_1000(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    image_system, desktop_session = _modules(monkeypatch)

    def fake_container_run(_name: str, argv: list[str], **_kwargs: Any) -> Any:
        stdout = "1001\n" if argv == ["id", "-u", "pi"] else ""
        return SimpleNamespace(returncode=0, stdout=stdout, stderr="")

    with pytest.raises(RuntimeError, match="uid 1000"):
        desktop_session.set_up_user(image_system.MACHINE, "hash", fake_container_run)


def test_the_arm_desktop_starts_labwc_as_a_login_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _image_system, desktop_session = _modules(monkeypatch)
    calls: list[list[str]] = []

    def fake_run(command: list[str], **_kwargs: Any) -> SimpleNamespace:
        calls.append(command)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(desktop_session.subprocess, "run", fake_run)
    desktop_session.start_desktop("onesheet-test")
    command = calls[0]
    assert command[:6] == [
        "systemd-run",
        "--machine",
        "onesheet-test",
        "--uid",
        "pi",
        "--property=PAMName=login",
    ]
    assert "--setenv=WLR_BACKENDS=headless" in command
    assert "--setenv=WLR_RENDERER=pixman" in command
    assert "--setenv=WLR_LIBINPUT_NO_DEVICES=1" in command
    assert command[-2:] == ["--", "/usr/bin/labwc"]


def test_a_desktop_that_does_not_start_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    _image_system, desktop_session = _modules(monkeypatch)

    def fake_run(_command: list[str], **_kwargs: Any) -> SimpleNamespace:
        return SimpleNamespace(returncode=1, stdout="", stderr="login error")

    monkeypatch.setattr(desktop_session.subprocess, "run", fake_run)
    with pytest.raises(RuntimeError, match="login error"):
        desktop_session.start_desktop("onesheet-test")


def test_the_arm_runner_sets_up_pi_starts_the_desktop_and_waits_after_each_start() -> None:
    run_text = RUN.read_text(encoding="utf-8")
    starts = run_text.count("machine.start()")
    assert starts == EXPECTED_STARTS
    assert run_text.count("_start_pi_session(machine, disk)") == EXPECTED_RESTARTS
    assert run_text.count("_start_pi_session(machine, disk, password_hash)") == 1
    assert "password_hash = prepare_rootfs(" in run_text
    assert 'step("Set up the pi user")' in run_text
    assert 'step("Start pi\'s desktop session")' in run_text
    assert 'step("Wait for pi\'s desktop session")' in run_text
    session = run_text[run_text.index("def _start_pi_session(") :]
    session = session[: session.index("def run_phases(")]
    assert session.index("wait_for_desktop_session()") < session.index(
        "check_user_namespaces(MACHINE, container_run)"
    )
    assert 'step("Check user namespaces")' in session
    assert "LightDM's automatic login and Raspberry Pi's first-start setup are not tested" in (
        run_text
    )
    assert "they need text consoles that a container doesn't have" in run_text
    assert "Raspberry Pi OS, not of OneSheet" in run_text
    sources = "\n".join(
        path.read_text(encoding="utf-8") for path in (IMAGE_SYSTEM, DESKTOP_SESSION, RUN)
    )
    assert "user@1000.service" not in sources
    assert "enable-linger" not in sources


def test_the_arm_runner_checks_user_namespaces_as_pi(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    image_system, desktop_session = _modules(monkeypatch)
    calls: list[tuple[str, list[str], dict[str, Any]]] = []

    def fake_container_run(machine: str, argv: list[str], **kwargs: Any) -> SimpleNamespace:
        calls.append((machine, argv, kwargs))
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    desktop_session.check_user_namespaces(image_system.MACHINE, fake_container_run)
    assert calls[0][0] == image_system.MACHINE
    assert calls[0][1] == ["unshare", "--user", "--map-root-user", "true"]
    assert calls[0][2]["user"] == "pi"
    assert calls[0][2]["check"] is False


def test_blocked_user_namespaces_stop_with_the_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    image_system, desktop_session = _modules(monkeypatch)

    def fake_container_run(_machine: str, _argv: list[str], **_kwargs: Any) -> Any:
        return SimpleNamespace(
            returncode=1, stdout="", stderr="unshare: unshare failed: Operation not permitted\n"
        )

    with pytest.raises(RuntimeError) as caught:
        desktop_session.check_user_namespaces(image_system.MACHINE, fake_container_run)
    assert "User namespaces are blocked inside the container" in str(caught.value)
    assert "Operation not permitted" in str(caught.value)
