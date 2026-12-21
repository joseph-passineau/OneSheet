"""Tests for uninstalling OneSheet and the installed service file."""

from __future__ import annotations

from pathlib import Path

from fake_pi_state import PACKAGING
from installer_helpers import FakePi, called

SWAYIDLE_LINE = "swayidle -w timeout 600 'wlopm --off \\*' resume 'wlopm --on \\*' &"
EXISTING_AUTOSTART = f"existing line 1\nexisting line 2\n{SWAYIDLE_LINE}\n"
MAX_INSTALL_LINES = 60


def test_installing_leaves_the_script_short_and_the_service_restarting() -> None:
    install = (PACKAGING.parent / "site" / "install.sh").read_text(encoding="utf-8")
    assert len(install.splitlines()) < MAX_INSTALL_LINES
    service = (PACKAGING / "onesheet.service").read_text(encoding="utf-8")
    service_lines = service.splitlines()
    assert "Restart=on-failure" in service_lines
    assert "RestartSec=5" in service_lines
    assert "RestartSec=500" not in service_lines
    assert "StartLimitIntervalSec=0" in service_lines
    assert "ExecStart=%h/.local/share/onesheet/current/bin/python -m onesheet" in service
    assert "--port" not in service
    assert "network-online" not in service
    assert "Requires=" not in service


def test_uninstall_removes_what_it_added_and_keeps_data(tmp_path: Path) -> None:
    pi = FakePi(tmp_path, autostart=EXISTING_AUTOSTART)
    data = pi.home / ".onesheet"
    data.mkdir()
    (data / "keep.txt").write_text("my history\n", encoding="utf-8")
    assert pi.run_install().returncode == 0
    assert "# OneSheet kiosk start" in pi.autostart_path().read_text(encoding="utf-8")

    result = pi.run_uninstall()
    assert result.returncode == 0, result.stderr
    assert "OneSheet is removed" in result.stdout
    assert (data / "keep.txt").read_text(encoding="utf-8") == "my history\n"
    assert not (pi.home / ".local/share/onesheet").exists()
    assert not pi.service_path().exists()
    assert pi.autostart_path().read_text(encoding="utf-8") == EXISTING_AUTOSTART
    state = pi.state()
    assert state["systemd"] == {"enabled": False, "active": False}
    assert state["linger"] is False
    assert state["blanking"] is True
    assert not called(state, "sysctl")
    assert called(state, "raspi-config", "do_blanking", "0")
    assert called(state, "loginctl", "disable-linger")


def test_packaging_does_not_set_system_network_settings() -> None:
    for name in ("setup.sh", "uninstall"):
        text = (PACKAGING / name).read_text(encoding="utf-8")
        assert "sysctl" not in text
        assert "90-onesheet.conf" not in text


def test_uninstall_removes_an_autostart_file_it_created(tmp_path: Path) -> None:
    pi = FakePi(tmp_path, autostart=None)
    pi.update_state(blanking=False)
    assert pi.run_install().returncode == 0
    assert pi.autostart_path().exists()
    assert pi.run_uninstall().returncode == 0
    assert not pi.autostart_path().exists()
    assert not called(pi.state(), "raspi-config", "do_blanking", "0")


def test_uninstall_leaves_blanking_off_when_it_was_off_before(tmp_path: Path) -> None:
    pi = FakePi(tmp_path, autostart="other line\n")
    pi.update_state(blanking=False)
    assert pi.run_install().returncode == 0
    pi.clear_calls()
    assert pi.run_uninstall().returncode == 0
    state = pi.state()
    assert state["blanking"] is False
    assert not called(state, "raspi-config", "do_blanking", "0")
    assert pi.autostart_path().read_text(encoding="utf-8") == "other line\n"


def test_uninstall_closes_the_kiosk_before_removing_files(tmp_path: Path) -> None:
    pi = FakePi(tmp_path, autostart="other line\n")
    pi.update_state(blanking=False)
    assert pi.run_install().returncode == 0
    current = pi.home / ".local" / "share" / "onesheet" / "current"
    current.unlink()
    current.mkdir()
    marker = tmp_path / "kiosk-exit.txt"
    kiosk = current / "onesheet-kiosk"
    kiosk.write_text(
        f'#!/bin/sh\nprintf "%s" "$*" > "{marker.as_posix()}"\n',
        encoding="utf-8",
        newline="\n",
    )
    kiosk.chmod(0o755)
    result = pi.run_uninstall()
    assert result.returncode == 0, result.stderr
    assert marker.read_text(encoding="utf-8") == "--exit"


def test_install_and_uninstall_keep_linger_that_was_already_on(tmp_path: Path) -> None:
    pi = FakePi(tmp_path, autostart=EXISTING_AUTOSTART)
    pi.update_state(linger=True)
    first = pi.run_install()
    assert first.returncode == 0, first.stderr
    assert not (pi.home / ".local/share/onesheet/linger-enabled").exists()
    state = pi.state()
    assert state["linger"] is True
    assert called(state, "loginctl", "show-user", "pi", "--property=Linger", "--value")
    assert not called(state, "loginctl", "enable-linger")
    pi.clear_calls()
    assert pi.run_uninstall().returncode == 0
    state = pi.state()
    assert state["linger"] is True
    assert not called(state, "loginctl", "disable-linger")


def test_uninstall_keeps_data_when_remove_data_is_not_confirmed(tmp_path: Path) -> None:
    pi = FakePi(tmp_path)
    assert pi.run_install().returncode == 0
    assert (pi.home / ".onesheet").exists()
    result = pi.run_uninstall(["--remove-data"], stdin="n\n")
    assert result.returncode == 0
    assert (pi.home / ".onesheet").exists()


def test_uninstall_removes_data_after_confirmation(tmp_path: Path) -> None:
    pi = FakePi(tmp_path)
    assert pi.run_install().returncode == 0
    result = pi.run_uninstall(["--remove-data"], stdin="y\n")
    assert result.returncode == 0
    assert not (pi.home / ".onesheet").exists()
    assert not (pi.home / ".local/share/onesheet").exists()
