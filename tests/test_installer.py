"""Tests for the installer command, setup steps and refusals."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fake_pi_state import PACKAGING
from installer_helpers import FakePi, call_names, called

GUIDE_URL = "https://joseph-passineau.github.io/OneSheet/"
SYSTEM_REFUSAL = f"OneSheet needs Raspberry Pi OS (64-bit) with desktop. See the guide: {GUIDE_URL}"
STEP_COUNT = 8
READY_LINE = "OneSheet is ready. Restart the Raspberry Pi to start the show."
FAILURE_START = "OneSheet could not finish; the details are in "
PIP_INSTALL_CALLS = 2
SCRIPT_LAUNCHERS = 2
DAMAGED_SHA256 = "0" * 64


def _change_scenario(pi: FakePi, scenario: str) -> None:
    if scenario == "arch":
        pi.update_state(machine="x86_64")
    elif scenario == "debian":
        pi.update_state(os_release='ID=debian\nVERSION_ID="12"\nVERSION_CODENAME=bookworm\n')
    elif scenario == "desktop":
        pi.set_has_desktop(False)
    elif scenario == "admin":
        pi.update_state(uid=0)
    elif scenario == "space":
        pi.update_state(free_kb=500_000)
    elif scenario == "offline":
        pi.update_state(offline=True)
    else:
        raise AssertionError(scenario)


@pytest.mark.parametrize(
    ("scenario", "message"),
    [
        ("arch", SYSTEM_REFUSAL),
        ("debian", SYSTEM_REFUSAL),
        ("desktop", SYSTEM_REFUSAL),
        ("admin", "Run this command without sudo. It will ask for the password if needed."),
        ("space", "Not enough space on the card. Free at least 1 GB, then try again."),
        ("offline", "The internet can't be reached. Check the Wi-Fi, then try again."),
    ],
)
def test_the_installer_refuses_before_any_change(
    tmp_path: Path, scenario: str, message: str
) -> None:
    pi = FakePi(tmp_path)
    _change_scenario(pi, scenario)
    result = pi.run_install()
    assert result.returncode != 0
    assert message in result.stderr
    assert not (pi.home / ".onesheet").exists()
    allowed = {"uname", "id", "cat", "df", "curl", "rm"}
    assert set(call_names(pi.state())) <= allowed


def test_the_restart_question_reads_from_the_terminal_device_not_stdin() -> None:
    setup = (PACKAGING / "setup.sh").read_text(encoding="utf-8")
    assert "[ -t 0 ]" not in setup
    assert "exec 4<>/dev/tty" in setup
    assert "read -r answer <&4" in setup


def test_the_installer_tests_start_scripts_in_their_own_session() -> None:
    helpers = (Path(__file__).with_name("installer_helpers.py")).read_text(encoding="utf-8")
    assert helpers.count("start_new_session=True") == SCRIPT_LAUNCHERS


def test_activate_requires_the_health_version_to_match(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pi = FakePi(tmp_path)
    pi.update_state(health_version="9.9.9")
    monkeypatch.setenv("ONESHEET_HEALTH_ATTEMPTS", "2")
    result = pi.run_install()
    assert result.returncode != 0
    assert FAILURE_START in result.stdout


def test_the_installer_reads_the_linger_value_with_show_user() -> None:
    setup = (PACKAGING / "setup.sh").read_text(encoding="utf-8")
    assert 'loginctl show-user "$USER_NAME" --property=Linger --value' in setup
    assert "show-linger" not in setup


def test_the_installer_syncs_before_marking_a_version_complete() -> None:
    setup = (PACKAGING / "setup.sh").read_text(encoding="utf-8")
    assert setup.index("\n    sync\n") < setup.index(': > "$VERSION_DIR/complete"')


def test_the_installer_makes_the_folder_private_before_writing_its_log() -> None:
    lines = (PACKAGING / "setup.sh").read_text(encoding="utf-8").splitlines()
    mkdir_line = lines.index('mkdir -p "$LOG_DIR"')
    assert lines[mkdir_line + 1] == 'chmod 700 "$HOME/.onesheet"'
    assert lines[mkdir_line + 2] == 'exec >>"$LOG_FILE" 2>&1'


@pytest.mark.parametrize("setting", ["release_missing", "archive_missing"])
def test_a_missing_release_file_is_not_blamed_on_the_network(tmp_path: Path, setting: str) -> None:
    pi = FakePi(tmp_path)
    pi.update_state(**{setting: True})
    result = pi.run_install()
    assert result.returncode != 0
    assert "This version can't be downloaded. Try again later." in result.stderr
    assert "Wi-Fi" not in result.stderr


def test_a_download_with_the_wrong_checksum_is_refused(tmp_path: Path) -> None:
    pi = FakePi(tmp_path)
    state = pi.state()
    state["release"]["sha256"] = DAMAGED_SHA256
    pi.set_state(state)
    result = pi.run_install()
    assert result.returncode != 0
    assert "The download was damaged; try again, and the details are in " in result.stderr
    assert not (pi.home / ".local" / "share" / "onesheet").exists()
    assert not pi.service_path().exists()


def test_version_option_downloads_that_release(tmp_path: Path) -> None:
    pi = FakePi(tmp_path, version="1.0.0-rc1")
    result = pi.run_install(["--version", "1.0.0-rc1"])
    assert result.returncode == 0, result.stderr
    urls = [
        item
        for call in pi.state()["calls"]
        if call[0] == "curl"
        for item in call
        if item.startswith("http")
    ]
    assert any("/releases/download/v1.0.0-rc1/release.json" in url for url in urls)
    assert (pi.home / ".local/share/onesheet/versions/1.0.0-rc1/complete").exists()


def _systemctl_changed(state: dict[str, Any]) -> list[str]:
    changed = []
    for call in state.get("calls", []):
        if call[0] == "systemctl" and any(
            item in {"enable", "restart", "daemon-reload", "disable"} for item in call[1:]
        ):
            changed.append(" ".join(str(item) for item in call))
    return changed


def _assert_version_installed(pi: FakePi, state: dict[str, Any]) -> None:
    assert state["packages"] == {"python3-venv": True, "chromium": True}
    assert len(state["pip_calls"]) == PIP_INSTALL_CALLS
    deps = state["pip_calls"][0]
    for flag in ("--no-index", "--require-hashes", "--only-binary", ":all:", "--find-links"):
        assert flag in deps
    assert "-r" in deps
    app = state["pip_calls"][1]
    for flag in ("--no-index", "--require-hashes", "--only-binary", ":all:"):
        assert flag in app
    assert any("app-requirements.txt" in item for item in app)
    assert pi.version_dir().joinpath("complete").exists()
    assert not pi.version_dir().joinpath("app-requirements.txt").exists()
    assert (pi.version_dir() / "onesheet-kiosk").read_text(encoding="utf-8") == (
        PACKAGING / "onesheet-kiosk"
    ).read_text(encoding="utf-8")
    assert (pi.version_dir() / "bin/python").exists()
    assert not called(state, "sysctl")
    assert called(state, "sync")


def _assert_services_and_desktop(pi: FakePi, state: dict[str, Any]) -> None:
    assert pi.service_path().read_text(encoding="utf-8") == (
        PACKAGING / "onesheet.service"
    ).read_text(encoding="utf-8")
    uninstall = pi.home / ".local/share/onesheet/uninstall"
    assert uninstall.read_text(encoding="utf-8") == (PACKAGING / "uninstall").read_text(
        encoding="utf-8"
    )
    assert state["systemd"] == {"enabled": True, "active": True}
    assert state["linger"] is True
    assert state["blanking"] is False
    assert state.get("rebooted", False) is False
    assert pi.link_file().exists()
    assert "versions" in pi.link_file().read_text(encoding="utf-8")
    autostart = pi.autostart_path().read_text(encoding="utf-8")
    assert autostart.startswith("other line\n")
    assert autostart.count("# OneSheet kiosk start") == 1
    assert autostart.count("# OneSheet kiosk end") == 1
    assert 'onesheet-kiosk" &' in autostart


def _assert_second_run_says_up_to_date(pi: FakePi, autostart: str) -> None:
    pi.clear_calls()
    second = pi.run_install()
    assert second.returncode == 0, second.stderr
    assert len(second.stdout.strip().splitlines()) == STEP_COUNT
    assert second.stdout.strip().splitlines()[-1] == "Already up to date"
    state = pi.state()
    assert call_names(state).count("apt-get") == 0
    assert call_names(state).count("tee") == 0
    assert not called(state, "sysctl")
    assert state["pip_calls"] == []
    assert _systemctl_changed(state) == []
    assert not called(state, "raspi-config", "do_blanking")
    assert not called(state, "loginctl", "enable-linger")
    assert pi.autostart_path().read_text(encoding="utf-8") == autostart


def test_first_install_then_a_second_says_already_up_to_date(tmp_path: Path) -> None:
    pi = FakePi(tmp_path, autostart="other line\n")
    first = pi.run_install()
    assert first.returncode == 0, first.stderr
    assert len(first.stdout.strip().splitlines()) == STEP_COUNT
    assert first.stdout.strip().splitlines()[-1] == READY_LINE
    assert "Already up to date" not in first.stdout
    state = pi.state()
    _assert_version_installed(pi, state)
    _assert_services_and_desktop(pi, state)
    autostart = pi.autostart_path().read_text(encoding="utf-8")
    _assert_second_run_says_up_to_date(pi, autostart)


INTERRUPTIONS = [
    ("after packages", {"command": "python3", "contains": ["venv"]}, False),
    ("after version", {"command": "venv_python", "contains": ["onesheet"]}, False),
    ("after check", {"command": "systemctl", "contains": ["daemon-reload"]}, False),
    ("after services", {"command": "raspi-config", "contains": ["do_blanking"]}, False),
    ("after blanking", {"command": "systemctl", "contains": ["restart"]}, False),
    ("after start", None, True),
]


def _run_stopped(pi: FakePi, failure: dict[str, object] | None, obstruct: bool) -> None:
    if failure is not None:
        pi.update_state(fail_next=[failure])
    if obstruct:
        config = pi.home / ".config"
        config.mkdir()
        (config / "labwc").write_text("not a folder\n", encoding="utf-8")
    first = pi.run_install()
    assert first.returncode != 0
    assert FAILURE_START in first.stdout
    log_file = pi.home / ".onesheet/logs/install.log"
    assert log_file.exists()
    assert log_file.read_text(encoding="utf-8").strip() != ""


def _finish_stopped(pi: FakePi, obstruct: bool, completed: bool) -> None:
    state = pi.state()
    state["fail_next"] = []
    pi.set_state(state)
    if obstruct:
        (pi.home / ".config/labwc").unlink()
    pi.clear_calls()
    second = pi.run_install()
    assert second.returncode == 0, second.stderr
    assert READY_LINE in second.stdout
    assert "Already up to date" not in second.stdout
    after = pi.state()
    assert call_names(after).count("apt-get") == 0
    if completed:
        assert after["pip_calls"] == []
    assert pi.version_dir().joinpath("complete").exists()
    assert pi.link_file().exists()
    assert pi.service_path().exists()
    assert "# OneSheet kiosk start" in pi.autostart_path().read_text(encoding="utf-8")


@pytest.mark.parametrize(("name", "failure", "obstruct"), INTERRUPTIONS)
def test_a_stopped_install_finishes_when_run_again(
    tmp_path: Path,
    name: str,
    failure: dict[str, object] | None,
    obstruct: bool,
) -> None:
    del name
    pi = FakePi(tmp_path, autostart=None if obstruct else "other line\n")
    _run_stopped(pi, failure, obstruct)
    completed = (pi.version_dir() / "complete").exists()
    _finish_stopped(pi, obstruct, completed)
