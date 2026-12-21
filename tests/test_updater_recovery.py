"""Tests for recovery after a power cut, locks and update service files."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from fake_pi_state import PACKAGING
from fastapi.testclient import TestClient
from installer_helpers import FakePi
from runner_helpers import FakeClock
from updater_archive import NEW, OLD
from updater_helpers import make_updater, note_rows, result_file
from web_app_helpers import make_service_app

import onesheet.update_engine as updater_module
from onesheet.update_files import (
    PENDING_FILE,
    RELOAD_SIGNAL,
    PendingUpdate,
    SystemService,
    UpdateLock,
    read_pending,
    write_pending,
)
from onesheet.updater import Updater
from onesheet.updates import UpdateStatus


class PowerCut(BaseException):
    """Stop the updater as a power cut would, keeping the files on disk."""


def _pending(home: Path) -> Path:
    return home / ".onesheet" / PENDING_FILE


def raise_power_cut(*_args: object, **_kwargs: object) -> None:
    raise PowerCut


def _cut(
    stage: str,
    updater: Updater,
    service: object,
    links: object,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    if stage == "during stop":
        monkeypatch.setattr(service, "stop", raise_power_cut)
        return
    if stage == "while waiting":
        monkeypatch.setattr(Updater, "_wait_healthy", raise_power_cut)
        return
    targets: dict[str, tuple[Any, str]] = {
        "after backup": (updater_module, "backup_database"),
        "after link": (links, "set_current"),
        "after start": (service, "start"),
    }
    if stage not in targets:
        raise AssertionError(stage)
    holder, name = targets[stage]
    original = getattr(holder, name)

    def cut(*args: Any, **kwargs: Any) -> None:
        original(*args, **kwargs)
        raise PowerCut

    monkeypatch.setattr(holder, name, cut)


POWER_CUT_STAGES = [
    "during stop",
    "after backup",
    "after link",
    "after start",
    "while waiting",
]
EARLY_CUT_STEPS = ["read_release", "download_archive", "extract_archive", "run_setup"]
PIP_INSTALL_CALLS = 2
HTTP_OK = 200


@pytest.mark.parametrize("stage", POWER_CUT_STAGES)
def test_a_power_cut_between_steps_five_and_seven_is_repaired(
    tmp_path: Path, stage: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    updater, world, links, fixture, _clock, _client = make_updater(tmp_path)
    service = updater.service
    assert service is not None
    _cut(stage, updater, service, links, monkeypatch)
    with pytest.raises(PowerCut):
        updater.run()
    assert _pending(fixture["home"]).exists()
    monkeypatch.undo()
    recovered = updater.recover()
    assert recovered is not None and recovered.status is UpdateStatus.UNDONE
    assert links.current_target() == fixture["install_root"] / "versions" / OLD
    assert note_rows(fixture["database"]) == ["old data"]
    assert not (fixture["versions"] / NEW).exists()
    assert not _pending(fixture["home"]).exists()
    assert not (fixture["home"] / ".onesheet" / "update").exists()
    assert not (fixture["install_root"] / "repair-update").exists()
    assert result_file(fixture["home"])["status"] == "undone"


@pytest.mark.parametrize("step", EARLY_CUT_STEPS)
def test_a_power_cut_during_the_early_steps_keeps_the_old_version_then_reruns(
    tmp_path: Path, step: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    updater, world, links, fixture, _clock, _client = make_updater(tmp_path)
    original = getattr(updater_module, step)

    def cut(*args: Any, **kwargs: Any) -> Any:
        original(*args, **kwargs)
        raise PowerCut

    monkeypatch.setattr(updater_module, step, cut)
    with pytest.raises(PowerCut):
        updater.run()
    assert links.current_target() == fixture["install_root"] / "versions" / OLD
    assert world.service_calls == []
    assert not _pending(fixture["home"]).exists()
    monkeypatch.undo()
    result = updater.run()
    assert result is not None and result.status is UpdateStatus.DONE
    assert links.current_target() == fixture["install_root"] / "versions" / NEW


def test_a_power_cut_right_after_the_pending_record_is_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    updater, _world, links, fixture, _clock, _client = make_updater(tmp_path)
    service = updater.service
    assert service is not None
    monkeypatch.setattr(service, "stop", raise_power_cut)
    with pytest.raises(PowerCut):
        updater.run()
    assert read_pending(_pending(fixture["home"])) is not None
    monkeypatch.undo()
    recovered = updater.recover()
    assert recovered is not None and recovered.status is UpdateStatus.UNDONE
    assert links.current_target() == fixture["install_root"] / "versions" / OLD
    assert note_rows(fixture["database"]) == ["old data"]
    assert not (fixture["versions"] / NEW).exists()


def test_recovery_leaves_the_files_alone_while_an_update_holds_the_lock(
    tmp_path: Path,
) -> None:
    updater, world, links, fixture, _clock, _client = make_updater(tmp_path)
    install_root = fixture["install_root"]
    old_target = install_root / "versions" / OLD
    new_target = install_root / "versions" / NEW
    new_target.mkdir(parents=True)
    links.set_current(new_target)
    pending_path = _pending(fixture["home"])
    write_pending(
        pending_path,
        PendingUpdate(
            old_version=OLD,
            new_version=NEW,
            old_target=str(old_target),
            new_target=str(new_target),
            database=str(fixture["database"]),
            backup=str(fixture["home"] / ".onesheet" / "update" / "backup.db"),
            kiosk_changed=False,
        ),
    )
    lock = UpdateLock(fixture["home"] / ".onesheet" / "update.lock")
    assert lock.acquire()
    try:
        assert updater.recover() is None
    finally:
        lock.release()
    assert pending_path.exists()
    assert links.current_target() == new_target
    recovered = updater.recover()
    assert recovered is not None and recovered.status is UpdateStatus.UNDONE
    assert links.current_target() == old_target
    assert not pending_path.exists()


def test_two_updaters_cannot_run_at_once(tmp_path: Path) -> None:
    updater, world, _links, fixture, clock, _client = make_updater(tmp_path)
    lock = UpdateLock(fixture["home"] / ".onesheet" / "update.lock")
    assert lock.acquire()
    try:
        assert updater.run() is None
    finally:
        lock.release()
    assert clock.now == updater_module.LOCK_WAIT_SECONDS
    assert world.requests == []
    assert world.service_calls == []
    assert not (fixture["home"] / ".onesheet" / "update-result.json").exists()


def test_the_updater_service_is_only_started_by_hand() -> None:
    service = (PACKAGING / "onesheet-update.service").read_text(encoding="utf-8")
    assert "Type=oneshot" in service
    assert "readlink -f %h/.local/share/onesheet/current" in service
    assert "/current/bin/python" not in service
    assert "-m onesheet.updater" in service
    assert "TimeoutStartSec=infinity" in service
    assert "10min" not in service
    assert "onesheet.updater --recover" not in service
    assert "[Install]" not in service
    assert "WantedBy" not in service
    main_service = (PACKAGING / "onesheet.service").read_text(encoding="utf-8")
    assert "ExecStartPre=-%h/.local/share/onesheet/repair-update" in main_service
    assert "current/bin/python -m onesheet.updater --recover" not in main_service
    assert "onesheet-update.service" not in main_service


def test_restarting_the_browser_only_signals_the_running_kiosk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    (runtime / "onesheet-kiosk.pid").write_text("4242\n", encoding="utf-8")
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    killed: list[tuple[int, int]] = []
    monkeypatch.setattr("os.kill", lambda pid, number: killed.append((pid, number)))
    SystemService(tmp_path).restart_browser()
    assert killed == [(4242, RELOAD_SIGNAL)]


def test_setup_update_only_does_the_steps_without_the_administrator(tmp_path: Path) -> None:
    pi = FakePi(tmp_path)
    result = pi.run_setup(["--update"])
    assert result.returncode == 0, result.stderr
    state = pi.state()
    assert state["packages"] == {"python3-venv": False, "chromium": False}
    assert len(state["pip_calls"]) == PIP_INSTALL_CALLS
    assert pi.version_dir().joinpath("complete").exists()
    assert (pi.version_dir() / "onesheet-kiosk").read_text(encoding="utf-8") == (
        PACKAGING / "onesheet-kiosk"
    ).read_text(encoding="utf-8")
    version_dir = pi.version_dir()
    assert (version_dir / "onesheet.service").read_text(encoding="utf-8") == (
        PACKAGING / "onesheet.service"
    ).read_text(encoding="utf-8")
    assert (version_dir / "onesheet-update.service").read_text(encoding="utf-8") == (
        PACKAGING / "onesheet-update.service"
    ).read_text(encoding="utf-8")
    assert (version_dir / "uninstall").exists()
    assert "# OneSheet kiosk start" in (version_dir / "autostart").read_text(encoding="utf-8")
    services = pi.home / ".config/systemd/user"
    assert not services.exists()
    assert not pi.autostart_path().exists()
    assert not (pi.home / ".local/share/onesheet/uninstall").exists()
    assert not pi.link_file().exists()
    names = [call[0] for call in state["calls"]]
    for forbidden in ("apt-get", "tee", "loginctl", "raspi-config"):
        assert forbidden not in names
    assert not any(
        call[0] == "systemctl" and any(word in {"start", "restart"} for word in call)
        for call in state["calls"]
    )


def test_a_service_left_alone_for_a_week_never_asks_github(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    requests: list[str] = []
    original_send = httpx.Client.send

    def spy(
        client: httpx.Client,
        request: httpx.Request,
        *args: Any,
        **kwargs: Any,
    ) -> httpx.Response:
        requests.append(str(request.url))
        return original_send(client, request, *args, **kwargs)

    monkeypatch.setattr(httpx.Client, "send", spy)
    clock = FakeClock()
    app = make_service_app(tmp_path, clock=clock)
    with TestClient(app) as client:
        clock.now += timedelta(days=7)
        assert client.get("/api/health").status_code == HTTP_OK
    assert not any("github" in url for url in requests)
