"""Actions of the made-up Raspberry Pi commands for the installer tests."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from fake_pi_overrides import to_msys
from fake_pi_state import (
    err,
    native_path,
    out,
    save_state,
    set_blanking,
)

from onesheet.version import normalize_version, versions_match

RASPI_BLANKING_ARGS = 2
VERSION_COMPARE_ARGS = 4
DEFAULT_SERVICE_PORT = 8080
KIOSK_HEALTH_PORT = 80
PORT_PATTERN = re.compile(r"--port\s+(\d+)")


def _service_health_port(state: dict[str, Any]) -> int:
    home = state.get("home")
    if not home:
        return KIOSK_HEALTH_PORT
    service = Path(str(home)) / ".config" / "systemd" / "user" / "onesheet.service"
    try:
        text = service.read_text(encoding="utf-8")
    except OSError:
        return KIOSK_HEALTH_PORT
    for line in text.splitlines():
        if line.startswith("ExecStart=") and "-m onesheet" in line and "--recover" not in line:
            match = PORT_PATTERN.search(line)
            return int(match.group(1)) if match else DEFAULT_SERVICE_PORT
    return KIOSK_HEALTH_PORT


def command_uname(state: dict[str, Any], _args: list[str]) -> None:
    out(state.get("machine", "aarch64"))


def command_id(state: dict[str, Any], args: list[str]) -> None:
    if "-u" in args:
        out(state.get("uid", 1000))
    elif "-un" in args:
        out(state.get("user", "pi"))
    else:
        out(f"uid={state.get('uid', 1000)}({state.get('user', 'pi')})")


def command_cat(state: dict[str, Any], args: list[str]) -> None:
    path = args[0] if args else ""
    if path.endswith("os-release"):
        out(state.get("os_release", ""), end="")
        return
    if path.endswith("90-onesheet.conf"):
        value = state.get("sysctl")
        if value is None:
            raise SystemExit(1)
        out(value, end="" if value.endswith("\n") else "\n")
        return
    try:
        out(Path(path).read_text(encoding="utf-8"), end="")
    except OSError as error:
        err(str(error))
        raise SystemExit(1) from None


def command_df(state: dict[str, Any], _args: list[str]) -> None:
    out("Filesystem 1024-blocks Used Available Capacity Mounted on")
    out(f"/dev/root 30000000 1000000 {state.get('free_kb', 2000000)} 50% /")


def write_output(output: str | None, content: bytes) -> None:
    if output is None:
        sys.stdout.buffer.write(content)
    else:
        Path(output).write_bytes(content)


def command_curl(state: dict[str, Any], args: list[str]) -> None:
    if state.get("offline"):
        err("curl: (6) Could not resolve host")
        raise SystemExit(6)
    output = args[args.index("-o") + 1] if "-o" in args else None
    url = args[-1]
    release_file = url.endswith("/release.json")
    archive_name = state["release"]["name"]
    missing = state.get("release_missing") if release_file else state.get("archive_missing")
    if (release_file or url.endswith(archive_name)) and missing:
        err("curl: (22) The requested URL returned error: 404")
        raise SystemExit(22)
    if release_file:
        write_output(output, json.dumps(state["release"]).encode("utf-8"))
        return
    if "/api/health" in url:
        port = urlparse(url).port or 80
        if port != _service_health_port(state):
            raise SystemExit(7)
        remaining = int(state.get("health_fail_times", 0))
        if remaining > 0:
            state["health_fail_times"] = remaining - 1
            save_state(state)
            raise SystemExit(7)
        ready = bool(state["systemd"]["active"] and state.get("health_ready", True))
        version = state.get("health_version", state["version"])
        body = {"version": version, "playing": False, "ready": ready}
        out(json.dumps(body, separators=(",", ":")))
        return
    if url.endswith(archive_name):
        write_output(output, Path(state["archive_source"]).read_bytes())
        return
    err(f"curl: unexpected url {url}")
    raise SystemExit(22)


def command_sha256sum(state: dict[str, Any], args: list[str]) -> None:
    if state.get("damaged_archive"):
        out("made-up-damage  FAILED")
        raise SystemExit(1)
    if args and args != ["-c", "-"]:
        target = Path(args[0])
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        out(f"{digest}  {target}")
        return
    data = sys.stdin.read().strip()
    expected, _, filename = data.partition("  ")
    target = native_path(filename.strip())
    if not target.exists():
        target = Path(str(state["archive_source"]))
    actual = hashlib.sha256(target.read_bytes()).hexdigest()
    if actual != expected:
        out(f"{filename}: FAILED")
        raise SystemExit(1)
    out(f"{filename}: OK")


def command_dpkg(state: dict[str, Any], args: list[str]) -> None:
    if args and args[0] == "-s" and len(args) > 1 and state.get("packages", {}).get(args[1]):
        return
    raise SystemExit(1)


def command_apt_get(state: dict[str, Any], args: list[str]) -> None:
    if "install" in args:
        packages = [arg for arg in args[args.index("install") + 1 :] if not arg.startswith("-")]
        for package in packages:
            state.setdefault("packages", {})[package] = True
        save_state(state)
        out("Setting up made-up packages")


def command_tee(state: dict[str, Any], args: list[str]) -> None:
    content = sys.stdin.read()
    path = args[-1]
    if path.endswith("90-onesheet.conf"):
        state["sysctl"] = content
        save_state(state)
        return
    Path(path).write_text(content, encoding="utf-8")


def command_loginctl(state: dict[str, Any], args: list[str]) -> None:
    if args and args[0] == "show-linger":
        out(f"Linger={'yes' if state.get('linger') else 'no'}")
    elif args and args[0] == "enable-linger":
        state["linger"] = True
        save_state(state)
    elif args and args[0] == "disable-linger":
        state["linger"] = False
        save_state(state)
    else:
        raise SystemExit(1)


def _systemctl_changes(service: dict[str, bool], words: list[str]) -> None:
    if "enable" in words:
        service["enabled"] = True
    if "disable" in words:
        service["enabled"] = False
    if "restart" in words:
        service["active"] = True
    if "inactive" in words or "stop" in words:
        service["active"] = False
    if "disable" in words and "--now" in words:
        service["active"] = False


def command_systemctl(state: dict[str, Any], args: list[str]) -> None:
    service = state["systemd"]
    words = [arg for arg in args if arg != "--user"]
    if "daemon-reload" in words:
        return
    if "is-enabled" in words and not service.get("enabled"):
        raise SystemExit(1)
    if "is-active" in words and not service.get("active"):
        raise SystemExit(1)
    if "is-enabled" in words or "is-active" in words:
        return
    _systemctl_changes(service, words)
    save_state(state)


def command_raspi_config(state: dict[str, Any], args: list[str]) -> None:
    if args[:RASPI_BLANKING_ARGS] == ["nonint", "get_blanking"]:
        out("0" if state.get("blanking") else "1")
        return
    if args[:RASPI_BLANKING_ARGS] == ["nonint", "do_blanking"] and len(args) > RASPI_BLANKING_ARGS:
        state["blanking"] = args[RASPI_BLANKING_ARGS] == "0"
        set_blanking(state, bool(state["blanking"]))
        save_state(state)
        return
    raise SystemExit(1)


def command_ln(_state: dict[str, Any], args: list[str]) -> None:
    if "-s" not in args:
        raise SystemExit(1)
    positional = [arg for arg in args if not arg.startswith("-")]
    Path(positional[1]).write_text(positional[0], encoding="utf-8")


def command_readlink(_state: dict[str, Any], args: list[str]) -> None:
    try:
        out(to_msys(Path(args[0]).read_text(encoding="utf-8")))
    except OSError:
        raise SystemExit(1) from None


def command_rm(state: dict[str, Any], args: list[str]) -> None:
    recursive = any("r" in arg for arg in args if arg.startswith("-"))
    for target in [arg for arg in args if not arg.startswith("-")]:
        if target.endswith("90-onesheet.conf"):
            state["sysctl"] = None
            save_state(state)
            continue
        path = Path(target)
        if path.is_dir() and recursive:
            shutil.rmtree(path)
        elif path.is_dir():
            path.rmdir()
        elif path.exists():
            path.unlink()


def command_reboot(state: dict[str, Any], _args: list[str]) -> None:
    state["rebooted"] = True
    save_state(state)


def _write_venv_python(directory: Path) -> None:
    bin_dir = directory / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    python = bin_dir / "python"
    script = Path(__file__).with_name("fake_pi_command.py").as_posix()
    real = Path(sys.executable).as_posix()
    python.write_text(f'#!/bin/sh\nexec "{real}" "{script}" venv_python "$@"\n', encoding="utf-8")
    python.chmod(0o755)


def command_python3(state: dict[str, Any], args: list[str]) -> None:
    if args[:2] == ["-m", "venv"]:
        _write_venv_python(Path(args[2]))
        return
    save_state(state)
    completed = subprocess.run([sys.executable, *args], capture_output=True, check=False)
    sys.stdout.buffer.write(completed.stdout.replace(b"\r\n", b"\n"))
    sys.stderr.buffer.write(completed.stderr.replace(b"\r\n", b"\n"))
    raise SystemExit(completed.returncode)


def command_venv_python(state: dict[str, Any], args: list[str]) -> None:
    if args[:2] == ["-m", "pip"]:
        state.setdefault("pip_calls", []).append(args)
        save_state(state)
        return
    if args[:2] == ["-m", "onesheet.version"]:
        if len(args) == VERSION_COMPARE_ARGS and versions_match(args[2], args[3]):
            return
        raise SystemExit(1)
    if args[:2] == ["-m", "onesheet"] and "--version" in args:
        if state.get("version_fail"):
            err("made-up failure starting the new version")
            raise SystemExit(1)
        out(state.get("version_output", normalize_version(state["version"])))
        return
    err(f"venv python: unexpected {args}")
    raise SystemExit(1)
