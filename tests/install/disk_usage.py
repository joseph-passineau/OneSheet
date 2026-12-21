"""Print disk use for the ARM test container and runner, and clean build leftovers."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from arm_log import say
from arm_log import step as print_step

MIN_FREE_KB = 1536 * 1024
CONTAINER_USAGE_PATHS = (
    "/opt/onesheet-test",
    "/home/pi/.cache",
    "/home/pi/.local/share/onesheet",
)
CLEANUP_PATHS = (
    "/opt/onesheet-test/repos",
    "/root/.cache/uv",
    "/root/.cache/pip",
    "/home/pi/.cache/uv",
    "/home/pi/.cache/pip",
)
DU_COMMAND = "du -sh " + " ".join(CONTAINER_USAGE_PATHS) + " 2>/dev/null || true"
CLEANUP_COMMAND = "rm -rf " + " ".join(CLEANUP_PATHS)


def _completed_text(completed: subprocess.CompletedProcess[str]) -> str:
    text = completed.stdout
    if completed.stderr:
        text += ("\n" if text and not text.endswith("\n") else "") + completed.stderr
    return text.strip()


class DiskUsage:
    def __init__(self, work_folder: Path) -> None:
        self.work_folder = work_folder
        self.machine: Any | None = None
        self._last_step = ""
        self._last_du = ""

    def _running_machine(self) -> Any | None:
        if self.machine is None:
            return None
        process = getattr(self.machine, "process", None)
        if process is None or process.poll() is not None:
            return None
        return self.machine

    def _host_report(self) -> str:
        completed = subprocess.run(
            ["df", "-h", str(self.work_folder)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        return f"Runner work folder (df -h {self.work_folder}):\n{_completed_text(completed)}"

    def step(self, name: str) -> None:
        print_step(name)
        blocks: list[str] = []
        machine = self._running_machine()
        if machine is not None:
            inside = machine.run(["/bin/sh", "-c", "df -h /"], timeout=30.0)
            blocks.append(f"Inside container (df -h /):\n{inside.strip()}")
        blocks.append(self._host_report())
        self._last_step = "\n".join(blocks)
        say(self._last_step)

    def _report_du(self, label: str) -> None:
        machine = self._running_machine()
        if machine is None:
            return
        output = machine.run(["/bin/sh", "-c", DU_COMMAND], timeout=60.0)
        self._last_du = f"du -sh after {label}:\n{output.strip()}"
        say(self._last_du)

    def after_build(self) -> None:
        self._report_du("build")
        machine = self._running_machine()
        if machine is not None:
            machine.run(["/bin/sh", "-c", CLEANUP_COMMAND], timeout=120.0)

    def after_phase(self, label: str) -> None:
        self._report_du(label)

    def before_phase(self) -> None:
        machine = self._running_machine()
        if machine is None:
            return
        output = machine.run(["/bin/sh", "-c", "df -Pk /"], timeout=30.0)
        lines = output.strip().splitlines()
        fields = lines[-1].split() if len(lines) > 1 else []
        try:
            available = int(fields[3])
        except (IndexError, ValueError):
            raise RuntimeError(f"Could not read the card free space:\n{output}") from None
        say(f"Card free space before phase: {available} KB")
        if available < MIN_FREE_KB:
            numbers = "\n".join(block for block in (self._last_step, self._last_du) if block)
            raise RuntimeError(f"The test card is too small.\n{numbers}\nAvailable: {available} KB")
