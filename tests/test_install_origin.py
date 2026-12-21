"""Tests for the fake origin port check and startup wait in the ARM tests."""

from __future__ import annotations

import importlib
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

ROOT = Path(__file__).resolve().parent.parent
INSTALL_FOLDER = ROOT / "tests" / "install"
IMAGE_SYSTEM = INSTALL_FOLDER / "image_system.py"
ORIGIN_CONTROL = INSTALL_FOLDER / "origin_control.py"
EXPECTED_EXTRA_BYTES = 8 * 1024 * 1024 * 1024
LISTEN_OUTPUT = (
    "State Recv-Q Send-Q Local Address:Port Peer Address:Port Process\n"
    'LISTEN 0 4096 0.0.0.0:443 0.0.0.0:* users:(("other",pid=123,fd=4))\n'
)


def _module(monkeypatch: pytest.MonkeyPatch, name: str) -> Any:
    monkeypatch.syspath_prepend(str(INSTALL_FOLDER))
    return cast(Any, importlib.import_module(name))


def test_the_test_card_gets_eight_more_gigabytes(monkeypatch: pytest.MonkeyPatch) -> None:
    image_mount = _module(monkeypatch, "image_mount")
    assert image_mount.IMAGE_EXTRA_BYTES == EXPECTED_EXTRA_BYTES


def test_port_443_check_prints_the_listener_and_stops(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    origin_control = _module(monkeypatch, "origin_control")
    calls: list[tuple[str, list[str], dict[str, Any]]] = []

    def fake_run(machine: str, argv: list[str], **kwargs: Any) -> SimpleNamespace:
        calls.append((machine, argv, kwargs))
        return SimpleNamespace(returncode=0, stdout=LISTEN_OUTPUT, stderr="")

    with pytest.raises(RuntimeError) as caught:
        origin_control.check_port_443("onesheet-test", fake_run)
    output = capsys.readouterr().out
    assert calls[0][0] == "onesheet-test"
    assert calls[0][1] == ["/bin/sh", "-c", "ss -ltnp 'sport = :443'"]
    assert "Port 443 is already in use on the runner" in str(caught.value)
    assert "LISTEN 0 4096 0.0.0.0:443" in str(caught.value)
    assert "LISTEN 0 4096 0.0.0.0:443" in output


def test_port_443_check_continues_when_the_port_is_free(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    origin_control = _module(monkeypatch, "origin_control")

    def fake_run(_machine: str, _argv: list[str], **_kwargs: Any) -> SimpleNamespace:
        return SimpleNamespace(
            returncode=0, stdout="State Recv-Q Send-Q Local Address:Port\n", stderr=""
        )

    origin_control.check_port_443("onesheet-test", fake_run)


def test_a_stopped_origin_prints_the_journal_at_once(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    origin_control = _module(monkeypatch, "origin_control")
    commands: list[str] = []

    def fake_run(_machine: str, argv: list[str], **_kwargs: Any) -> SimpleNamespace:
        command = argv[2]
        commands.append(command)
        if command == origin_control.ACTIVE_COMMAND:
            return SimpleNamespace(returncode=3, stdout="failed\n", stderr="")
        if "journalctl -u onesheet-origin --no-pager" in command:
            return SimpleNamespace(
                returncode=0, stdout="origin failed with port error\n", stderr=""
            )
        raise AssertionError(command)

    with pytest.raises(RuntimeError, match="onesheet-origin.service stopped"):
        origin_control.wait_for_origin(
            "onesheet-test", "https://example.test/release.json", fake_run
        )
    output = capsys.readouterr().out
    assert commands == [origin_control.ACTIVE_COMMAND, origin_control.JOURNAL_COMMAND]
    assert "journalctl -u onesheet-origin --no-pager" in output
    assert "origin failed with port error" in output


def test_origin_wait_returns_when_the_release_answers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    origin_control = _module(monkeypatch, "origin_control")
    commands: list[list[str]] = []

    def fake_run(_machine: str, argv: list[str], **_kwargs: Any) -> SimpleNamespace:
        commands.append(argv)
        stdout = "active\n" if argv[2] == origin_control.ACTIVE_COMMAND else ""
        return SimpleNamespace(returncode=0, stdout=stdout, stderr="")

    origin_control.wait_for_origin("onesheet-test", "https://example.test/release.json", fake_run)
    assert commands[0] == ["/bin/sh", "-c", origin_control.ACTIVE_COMMAND]
    assert "https://example.test/release.json" in commands[1][2]


def test_start_origin_checks_port_443_before_starting_the_unit() -> None:
    image_system_text = IMAGE_SYSTEM.read_text(encoding="utf-8")
    check = "check_port_443(MACHINE, container_run)"
    assert check in image_system_text
    assert image_system_text.index(check) < image_system_text.index("subprocess.run(origin")
    assert "wait_origin(machine, release_url)" in image_system_text
    control_text = ORIGIN_CONTROL.read_text(encoding="utf-8")
    assert "ss -ltnp 'sport = :443'" in control_text
    assert "Port 443 is already in use on the runner" in control_text
    assert "journalctl -u onesheet-origin --no-pager" in control_text
