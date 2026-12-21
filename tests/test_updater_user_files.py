"""Tests for the service files, uninstall script and autostart block each version keeps."""

from __future__ import annotations

from pathlib import Path

import pytest
from updater_archive import (
    NEW_AUTOSTART,
    NEW_SERVICE,
    NEW_UNINSTALL,
    OLD_AUTOSTART,
    OLD_SERVICE,
    OLD_UNINSTALL,
)
from updater_helpers import make_updater

from onesheet.updates import UpdateStatus

SWITCH_RELOADS = 2


class PowerCut(BaseException):
    """Stop the updater right after it moves the current link."""


def _services(home: Path) -> Path:
    return home / ".config" / "systemd" / "user"


def _autostart(home: Path) -> Path:
    return home / ".config" / "labwc" / "autostart"


def _prepare_existing_autostart(home: Path) -> None:
    path = _autostart(home)
    path.parent.mkdir(parents=True)
    path.write_text("existing line\n", encoding="utf-8")


def _assert_old_files(home: Path, install_root: Path) -> None:
    assert (_services(home) / "onesheet.service").read_bytes() == OLD_SERVICE
    assert (_services(home) / "onesheet-update.service").read_bytes() == OLD_SERVICE
    assert (install_root / "uninstall").read_bytes() == OLD_UNINSTALL
    assert _autostart(home).read_text(encoding="utf-8") == (
        "existing line\n" + OLD_AUTOSTART.decode()
    )


def _assert_new_files(home: Path, install_root: Path) -> None:
    assert (_services(home) / "onesheet.service").read_bytes() == NEW_SERVICE
    assert (_services(home) / "onesheet-update.service").read_bytes() == NEW_SERVICE
    assert (install_root / "uninstall").read_bytes() == NEW_UNINSTALL
    assert _autostart(home).read_text(encoding="utf-8") == (
        "existing line\n" + NEW_AUTOSTART.decode()
    )


def test_a_good_update_installs_the_new_version_files_before_switching(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    updater, world, links, fixture, _clock, _client = make_updater(tmp_path)
    _prepare_existing_autostart(fixture["home"])
    seen_at_switch: list[bytes] = []
    original = links.set_current

    def watch(target: Path) -> None:
        seen_at_switch.append((_services(fixture["home"]) / "onesheet.service").read_bytes())
        original(target)

    monkeypatch.setattr(links, "set_current", watch)
    result = updater.run()
    assert result is not None and result.status is UpdateStatus.DONE
    assert seen_at_switch == [NEW_SERVICE]
    _assert_new_files(fixture["home"], fixture["install_root"])
    assert world.daemon_reloads == 1


def test_rollback_puts_the_old_version_files_back(tmp_path: Path) -> None:
    updater, world, _links, fixture, _clock, _client = make_updater(tmp_path)
    _prepare_existing_autostart(fixture["home"])
    world.health_mode = "never"
    result = updater.run()
    assert result is not None and result.status is UpdateStatus.UNDONE
    _assert_old_files(fixture["home"], fixture["install_root"])
    assert world.daemon_reloads == SWITCH_RELOADS


def test_recovery_after_a_power_cut_puts_the_old_version_files_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    updater, world, links, fixture, _clock, _client = make_updater(tmp_path)
    _prepare_existing_autostart(fixture["home"])
    original = links.set_current

    def cut(target: Path) -> None:
        original(target)
        raise PowerCut

    monkeypatch.setattr(links, "set_current", cut)
    with pytest.raises(PowerCut):
        updater.run()
    _assert_new_files(fixture["home"], fixture["install_root"])
    assert world.daemon_reloads == 1
    monkeypatch.undo()
    recovered = updater.recover()
    assert recovered is not None and recovered.status is UpdateStatus.UNDONE
    _assert_old_files(fixture["home"], fixture["install_root"])
    assert world.daemon_reloads == SWITCH_RELOADS
