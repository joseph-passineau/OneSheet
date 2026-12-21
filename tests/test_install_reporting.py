"""Tests for the ARM runner's progress lines, failure details and artifacts."""

from __future__ import annotations

import importlib
import re
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

ROOT = Path(__file__).resolve().parent.parent
INSTALL_FOLDER = ROOT / "tests" / "install"
IMAGE_SYSTEM = INSTALL_FOLDER / "image_system.py"
RUN = INSTALL_FOLDER / "run.py"
MINIMUM_STEPS = 8


def _modules(monkeypatch: pytest.MonkeyPatch) -> tuple[Any, Any, Any]:
    monkeypatch.syspath_prepend(str(INSTALL_FOLDER))
    arm_log = cast(Any, importlib.import_module("arm_log"))
    report = cast(Any, importlib.import_module("arm_report"))
    image_system = cast(Any, importlib.import_module("image_system"))
    return arm_log, report, image_system


def test_each_step_prints_the_time_before_it_starts(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    arm_log, _report, _image_system = _modules(monkeypatch)
    arm_log.step("prepare the image")
    output = capsys.readouterr().out
    assert re.search(r"\[\d\d:\d\d:\d\d \+\d+\.\d+s\] prepare the image", output)


def test_the_container_command_records_its_output_and_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    arm_log, _report, image_system = _modules(monkeypatch)

    def fake_run(_command: list[str], **_kwargs: Any) -> SimpleNamespace:
        return SimpleNamespace(returncode=1, stdout="probe output", stderr="probe error")

    monkeypatch.setattr(subprocess, "run", fake_run)
    image_system.container_run("onesheet-test", ["/bin/true"], check=False)
    record = arm_log.last_command()
    assert record["command"][-1] == "/bin/true"
    assert record["returncode"] == 1
    assert record["stdout"] == "probe output"
    assert record["stderr"] == "probe error"


def test_a_failed_run_prints_the_log_tail_last_command_and_copies_artifacts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    arm_log, report, _image_system = _modules(monkeypatch)
    rootfs = tmp_path / "work" / "rootfs"
    logs = rootfs / "home" / "pi" / ".onesheet" / "logs"
    logs.mkdir(parents=True)
    (rootfs / "var" / "log" / "journal").mkdir(parents=True)
    pictures = rootfs / "opt" / "onesheet-test" / "pictures"
    pictures.mkdir(parents=True)
    (pictures / "01-setup.png").write_bytes(b"picture")
    for name in ("install.log", "update.log", "onesheet.log"):
        (logs / name).write_text(f"{name} content\n", encoding="utf-8")
    nspawn_log = rootfs.parent / "nspawn.log"
    nspawn_log.write_text(
        "\n".join(f"line {number}" for number in range(1, 151)) + "\n",
        encoding="utf-8",
    )
    arm_log.record_command(
        ["systemd-run", "--machine", "onesheet-test", "--", "/bin/true"],
        returncode=1,
        stdout="last output",
        stderr="last error",
    )

    def fake_run(command: list[str], **_kwargs: Any) -> SimpleNamespace:
        assert command == [
            "journalctl",
            f"--directory={rootfs / 'var' / 'log' / 'journal'}",
            "--no-pager",
        ]
        return SimpleNamespace(returncode=0, stdout="journal line\n", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    machine = SimpleNamespace(process=SimpleNamespace(poll=lambda: 0), log_path=nspawn_log)
    artifacts = tmp_path / "artifacts"
    report.report_failure(RuntimeError("first error"), machine, rootfs, artifacts)
    output = capsys.readouterr().out
    assert "line 50" not in output
    assert "line 51" in output
    assert "line 150" in output
    assert "last output" in output
    assert "last error" in output
    assert (artifacts / "nspawn.log").read_text(encoding="utf-8") == nspawn_log.read_text(
        encoding="utf-8"
    )
    assert (artifacts / "journal.txt").read_text(encoding="utf-8") == "journal line\n"
    assert (artifacts / "install.log").read_text(encoding="utf-8") == "install.log content\n"
    assert (artifacts / "update.log").read_text(encoding="utf-8") == "update.log content\n"
    assert (artifacts / "onesheet.log").read_text(encoding="utf-8") == "onesheet.log content\n"
    assert (artifacts / "01-setup.png").read_bytes() == b"picture"


def test_a_report_error_never_hides_the_first_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _arm_log, report, _image_system = _modules(monkeypatch)

    def fail_report(*_args: object) -> None:
        raise RuntimeError("report failed")

    monkeypatch.setattr(report, "report_failure", fail_report)
    report.report_failure_safely(RuntimeError("first"), None, None, tmp_path / "artifacts")
    assert "Could not report the failure" in capsys.readouterr().out


def test_the_report_gets_the_journal_from_the_running_container(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _arm_log, report, image_system = _modules(monkeypatch)
    work = tmp_path / "work"
    rootfs = work / "rootfs"
    (rootfs / "var" / "log" / "journal").mkdir(parents=True)
    machine = SimpleNamespace(process=SimpleNamespace(poll=lambda: None), log_path=None)
    calls: list[tuple[str, list[str], dict[str, Any]]] = []

    def fake_container_run(name: str, argv: list[str], **kwargs: Any) -> SimpleNamespace:
        calls.append((name, argv, kwargs))
        return SimpleNamespace(
            returncode=0, stdout="container journal\n", stderr="container error\n"
        )

    def forbidden_run(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("the folder journal must not be read while the container runs")

    monkeypatch.setattr(image_system, "container_run", fake_container_run)
    monkeypatch.setattr(subprocess, "run", forbidden_run)
    artifacts = tmp_path / "artifacts"
    report.report_failure(RuntimeError("first error"), machine, rootfs, artifacts)
    assert calls == [
        (
            image_system.MACHINE,
            ["journalctl", "-b", "--no-pager"],
            {"timeout": report.JOURNAL_TIMEOUT, "check": False},
        )
    ]
    assert (artifacts / "journal.txt").read_text(encoding="utf-8") == (
        "container journal\ncontainer error\n"
    )


def test_the_report_saves_the_lightdm_logs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _arm_log, report, _image_system = _modules(monkeypatch)
    rootfs = tmp_path / "work" / "rootfs"
    lightdm = rootfs / "var" / "log" / "lightdm"
    lightdm.mkdir(parents=True)
    (lightdm / "lightdm.log").write_text("lightdm details\n", encoding="utf-8")
    (lightdm / "seat0-greeter.log").write_text("greeter details\n", encoding="utf-8")

    def fake_run(_command: list[str], **_kwargs: Any) -> SimpleNamespace:
        return SimpleNamespace(returncode=0, stdout="journal\n", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    artifacts = tmp_path / "artifacts"
    report.collect_artifacts(rootfs, artifacts, None, None)
    assert (artifacts / "lightdm" / "lightdm.log").read_text(encoding="utf-8") == (
        "lightdm details\n"
    )
    assert (artifacts / "lightdm" / "seat0-greeter.log").read_text(encoding="utf-8") == (
        "greeter details\n"
    )


def test_the_report_is_collected_before_the_image_closes_and_journal_folder_exists() -> None:
    run_source = RUN.read_text(encoding="utf-8")
    suite_source = run_source[run_source.index("def run_suite(") :]
    assert suite_source.index("report_failure_safely(") < suite_source.index("_close_run(")
    assert "rootfs.close()" in run_source
    assert run_source.count("step(") >= MINIMUM_STEPS
    system_source = IMAGE_SYSTEM.read_text(encoding="utf-8")
    assert '(root / "var" / "log" / "journal").mkdir' in system_source
