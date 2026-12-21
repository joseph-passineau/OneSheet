"""Helpers that run the installer with made-up Raspberry Pi commands."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, cast

from fake_pi_overrides import apply_overrides, write_overrides
from fake_pi_shell import real_tools, write_commands
from fake_pi_state import build_archive

REPO = Path(__file__).resolve().parent.parent
INSTALL_SCRIPT = REPO / "site" / "install.sh"
FAKE_SCRIPT = Path(__file__).resolve().parent / "fake_pi_command.py"


def bash_path() -> str:
    if os.name == "nt":
        candidate = Path(r"C:\Program Files\Git\usr\bin\bash.exe")
        if candidate.exists():
            return str(candidate)
    found = shutil.which("bash")
    if found is None:
        raise RuntimeError("bash is required for the installer tests")
    return found


WINDOWS_DRIVE_LENGTH = 2
STATE_READ_ATTEMPTS = 50
STATE_RETRY_SECONDS = 0.01


def msys_path(path: Path) -> str:
    text = path.as_posix()
    if os.name == "nt" and len(text) >= WINDOWS_DRIVE_LENGTH and text[1] == ":":
        return "/" + text[0].lower() + text[2:]
    return text


class FakePi:
    def __init__(
        self,
        tmp_path: Path,
        *,
        version: str = "1.0.0",
        autostart: str | None = None,
    ) -> None:
        self.base = tmp_path
        self.archive = build_archive(tmp_path, version)
        self.home = tmp_path / "home"
        self.home.mkdir()
        self.temp = tmp_path / "tmp"
        self.temp.mkdir()
        self.runtime = tmp_path / "runtime"
        self.runtime.mkdir()
        self.fake_bin = tmp_path / "bin"
        self.fake_bin.mkdir()
        self.state_path = tmp_path / "state.json"
        self.data_dir = self.state_path.with_name(self.state_path.name + ".d")
        self.calls_path = self.state_path.with_name(self.state_path.name + ".calls")
        self._write_wrappers()
        self.set_state(self.default_state(version))
        if autostart is not None:
            self.set_autostart(autostart)

    def default_state(self, version: str) -> dict[str, Any]:
        return {
            "machine": "aarch64",
            "uid": 1000,
            "user": "pi",
            "home": str(self.home),
            "os_release": 'ID=debian\nVERSION_ID="13"\nVERSION_CODENAME=trixie\n',
            "free_kb": 2000000,
            "offline": False,
            "release": {
                "version": version,
                "name": self.archive.path.name,
                "size": self.archive.path.stat().st_size,
                "sha256": self.archive.sha256,
            },
            "archive_source": str(self.archive.path),
            "packages": {"python3-venv": False, "chromium": False},
            "systemd": {"enabled": False, "active": False},
            "linger": False,
            "blanking": True,
            "sysctl": None,
            "version": version,
            "health_ready": True,
            "calls": [],
            "pip_calls": [],
            "fail_next": [],
        }

    def _write_wrappers(self) -> None:
        executable = msys_path(Path(sys.executable))
        script = msys_path(FAKE_SCRIPT)
        write_commands(self.fake_bin, executable, script)
        sudo = self.fake_bin / "sudo"
        sudo.write_text('#!/bin/sh\nexec "$@"\n', encoding="utf-8", newline="\n")
        sudo.chmod(0o755)
        self.set_has_desktop(True)

    def set_has_desktop(self, present: bool) -> None:
        labwc = self.fake_bin / "labwc"
        if present:
            labwc.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8", newline="\n")
            labwc.chmod(0o755)
        elif labwc.exists():
            labwc.unlink()

    def set_autostart(self, text: str) -> None:
        path = self.autostart_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def autostart_path(self) -> Path:
        return self.home / ".config" / "labwc" / "autostart"

    def set_state(self, state: dict[str, Any]) -> None:
        self.state_path.write_text(json.dumps(state), encoding="utf-8")
        write_overrides(state, self.data_dir)

    def state(self) -> dict[str, Any]:
        for attempt in range(STATE_READ_ATTEMPTS):
            try:
                text = self.state_path.read_text(encoding="utf-8")
                state = cast(dict[str, Any], json.loads(text))
                return apply_overrides(state, self.data_dir, self.calls_path)
            except PermissionError:
                if attempt == STATE_READ_ATTEMPTS - 1:
                    raise
                time.sleep(STATE_RETRY_SECONDS)
        raise AssertionError("unreachable")

    def update_state(self, **changes: Any) -> None:
        state = self.state()
        state.update(changes)
        self.set_state(state)

    def environment(self) -> dict[str, str]:
        env = dict(os.environ)
        env["PATH"] = f"{msys_path(self.fake_bin)}:/usr/bin:/bin"
        env["HOME"] = msys_path(self.home)
        env["TMPDIR"] = msys_path(self.temp)
        env["FAKE_PI_STATE"] = str(self.state_path)
        env["FAKE_PI_DATA"] = msys_path(self.data_dir)
        env["FAKE_PI_CALLS"] = msys_path(self.calls_path)
        env["FAKE_PI_LIB"] = msys_path(self.fake_bin / "fake_pi_lib.sh")
        env["FAKE_PI_VENV_TEMPLATE"] = msys_path(self.fake_bin / "fake_pi_venv_python.sh")
        env["XDG_RUNTIME_DIR"] = msys_path(self.runtime)
        env["REAL_BASH"] = bash_path()
        env["REAL_PYTHON"] = msys_path(Path(sys.executable))
        env.update(real_tools(bash_path()))
        env["USER"] = "pi"
        env["LANG"] = "C.UTF-8"
        return env

    def run_script(
        self,
        script: Path | str,
        args: list[str] | None = None,
        *,
        stdin: str | None = None,
        cwd: Path | None = None,
    ) -> subprocess.CompletedProcess[str]:
        command = [bash_path(), str(script), *(args or [])]
        return subprocess.run(
            command,
            input=stdin,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=self.environment(),
            cwd=cwd or REPO,
            timeout=60,
            check=False,
            start_new_session=True,
        )

    def run_install(self, args: list[str] | None = None) -> subprocess.CompletedProcess[str]:
        return self.run_script(INSTALL_SCRIPT, args)

    def run_setup(self, args: list[str] | None = None) -> subprocess.CompletedProcess[str]:
        return self.run_script(self.archive.folder / "setup.sh", args)

    def start_script(
        self,
        script: Path | str,
        args: list[str] | None = None,
    ) -> subprocess.Popen[str]:
        command = [bash_path(), str(script), *(args or [])]
        return subprocess.Popen(
            command,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=self.environment(),
            cwd=REPO,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )

    def wait_for_state(self, predicate: Any, timeout: float = 5.0) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            state = self.state()
            if predicate(state):
                return state
            time.sleep(0.02)
        raise AssertionError("the fake state did not reach the wanted condition")

    def run_uninstall(
        self,
        args: list[str] | None = None,
        *,
        stdin: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        root = self.home / ".local" / "share" / "onesheet"
        script = msys_path(root / "uninstall")
        return self.run_script(script, args, stdin=stdin, cwd=self.home)

    def version_dir(self, version: str | None = None) -> Path:
        return (
            self.home
            / ".local"
            / "share"
            / "onesheet"
            / "versions"
            / (version or self.archive.version)
        )

    def link_file(self) -> Path:
        return self.home / ".local" / "share" / "onesheet" / "current"

    def service_path(self) -> Path:
        return self.home / ".config" / "systemd" / "user" / "onesheet.service"

    def clear_calls(self) -> None:
        self.calls_path.write_text("", encoding="utf-8", newline="\n")
        (self.data_dir / "pip_calls").write_text("", encoding="utf-8", newline="\n")
        state = self.state()
        state["calls"] = []
        state["pip_calls"] = []
        self.set_state(state)


def call_names(state: dict[str, Any]) -> list[str]:
    return [str(call[0]) for call in state.get("calls", [])]


def called(state: dict[str, Any], command: str, *parts: str) -> bool:
    for call in state.get("calls", []):
        if call[0] != command:
            continue
        joined = " ".join(str(item) for item in call)
        if all(part in joined for part in parts):
            return True
    return False
