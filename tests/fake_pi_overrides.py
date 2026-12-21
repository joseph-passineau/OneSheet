"""State file helpers shared by the made-up Raspberry Pi tests."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from onesheet.version import normalize_version

DRIVE_LENGTH = 2
VARIABLE_KEYS = ("machine", "uid", "user", "home", "os_release", "free_kb", "version")


def to_msys(value: str) -> str:
    if os.name != "nt":
        return value
    text = Path(value).as_posix()
    if len(text) >= DRIVE_LENGTH and text[1] == ":":
        return "/" + text[0].lower() + text[2:]
    return text


def _parse_call_lines(text: str) -> list[list[str]]:
    return [line.split("\t") for line in text.splitlines() if line]


def _file_text(data: Path, name: str) -> str | None:
    path = data / name
    return path.read_text(encoding="utf-8") if path.exists() else None


def _read_flag(data: Path, name: str) -> bool | None:
    value = _file_text(data, name)
    return None if value is None else value.strip() == "1"


def _override_service_state(state: dict[str, Any], data: Path) -> None:
    systemd = state.setdefault("systemd", {})
    for name, key in (("systemd_enabled", "enabled"), ("systemd_active", "active")):
        value = _read_flag(data, name)
        if value is not None:
            systemd[key] = value
    for key in ("linger", "blanking"):
        value = _read_flag(data, key)
        if value is not None:
            state[key] = value


def _override_packages(state: dict[str, Any], data: Path) -> None:
    packages = dict(state.get("packages", {}))
    for marker in data.glob("package_*"):
        packages[marker.name[len("package_") :]] = True
    for name in packages:
        packages[name] = (data / f"package_{name}").exists()
    state["packages"] = packages


def _override_chromium(state: dict[str, Any], data: Path) -> None:
    for key in ("chromium_alive", "chromium_overlap"):
        value = _read_flag(data, key)
        if value is not None:
            state[key] = value
    pid = _file_text(data, "chromium_pid")
    if pid is not None and pid.strip().isdigit():
        state["chromium_pid"] = int(pid.strip())
    calls = _file_text(data, "chromium_calls")
    if calls is not None:
        state["chromium_calls"] = _parse_call_lines(calls)


def apply_overrides(state: dict[str, Any], data: Path, calls: Path) -> dict[str, Any]:
    """Merge the shell commands' state files into the JSON state."""
    _override_service_state(state, data)
    _override_packages(state, data)
    _override_chromium(state, data)
    state["sysctl"] = _file_text(data, "sysctl")
    state["rebooted"] = (data / "rebooted").exists()
    pip_text = _file_text(data, "pip_calls") or ""
    state["pip_calls"] = _parse_call_lines(pip_text)
    state["calls"] = _parse_call_lines(calls.read_text(encoding="utf-8")) if calls.exists() else []
    return state


def _write_value(data: Path, name: str, value: object) -> None:
    (data / name).write_text(str(value), encoding="utf-8", newline="\n")


def _write_variables(state: dict[str, Any], data: Path) -> None:
    for key in VARIABLE_KEYS:
        if key in state:
            _write_value(data, key, state[key])
    release = state.get("release", {})
    version_output = state.get("version_output", normalize_version(str(state.get("version", ""))))
    values = {
        "sleep_delay": state.get("sleep_delay", 0),
        "version_output": version_output,
        "health_version": state.get("health_version", state.get("version", "")),
        "health_fail_times": state.get("health_fail_times", 0),
        "chromium_exit_after": state.get("chromium_exit_after", 0),
        "release_json": json.dumps(release),
        "release_name": release.get("name", ""),
        "release_sha256": release.get("sha256", ""),
        "archive_source": to_msys(str(state.get("archive_source", ""))),
    }
    for name, value in values.items():
        _write_value(data, name, value)


def _write_flags(state: dict[str, Any], data: Path) -> None:
    flags = {
        "linger": bool(state.get("linger")),
        "blanking": bool(state.get("blanking")),
        "systemd_enabled": bool(state.get("systemd", {}).get("enabled")),
        "systemd_active": bool(state.get("systemd", {}).get("active")),
        "version_fail": bool(state.get("version_fail")),
        "rebooted": bool(state.get("rebooted")),
        "offline": bool(state.get("offline")),
        "release_missing": bool(state.get("release_missing")),
        "archive_missing": bool(state.get("archive_missing")),
        "health_ready": bool(state.get("health_ready", True)),
        "chromium_block": bool(state.get("chromium_block")),
    }
    for name, value in flags.items():
        path = data / name
        if value:
            path.write_text("1\n", encoding="utf-8", newline="\n")
        else:
            path.unlink(missing_ok=True)


def _write_sysctl_and_packages(state: dict[str, Any], data: Path) -> None:
    sysctl = state.get("sysctl")
    if sysctl is None:
        (data / "sysctl").unlink(missing_ok=True)
    else:
        (data / "sysctl").write_text(str(sysctl), encoding="utf-8", newline="\n")
    for name, installed in state.get("packages", {}).items():
        marker = data / f"package_{name}"
        if installed:
            marker.write_text("", encoding="utf-8")
        else:
            marker.unlink(missing_ok=True)


def _write_fail_rules(state: dict[str, Any], data: Path) -> None:
    rules = state.get("fail_next", [])
    fail_file = data / "fail_next"
    if not rules:
        fail_file.unlink(missing_ok=True)
        return
    lines = []
    for rule in rules:
        contains = ";".join(str(part) for part in rule.get("contains", []))
        code = rule.get("code", 1)
        lines.append(f"{rule.get('command', '')}|{contains}|{code}")
    fail_file.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def write_overrides(state: dict[str, Any], data: Path) -> None:
    """Write the simple state files read and changed by the shell commands."""
    data.mkdir(parents=True, exist_ok=True)
    _write_variables(state, data)
    _write_flags(state, data)
    _write_sysctl_and_packages(state, data)
    _write_fail_rules(state, data)
