"""Shared state and archive helpers for the made-up Raspberry Pi commands."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tarfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from onesheet.version import normalize_version

STATE_ENV = "FAKE_PI_STATE"
SYSCTL_PATH = "/etc/sysctl.d/90-onesheet.conf"
OS_RELEASE_PATH = "/etc/os-release"
DRIVE_LENGTH = 2
REPLACE_ATTEMPTS = 50
READ_ATTEMPTS = 50
STATE_RETRY_SECONDS = 0.01
DATA_SUFFIX = ".d"
CALLS_SUFFIX = ".calls"
VARIABLE_KEYS = ("machine", "uid", "user", "home", "os_release", "free_kb", "version")
PACKAGING = Path(__file__).resolve().parent.parent / "packaging"
SWAYIDLE_LINE = "swayidle -w timeout 600 'wlopm --off \\*' resume 'wlopm --on \\*' &"
PACKAGING_FILES = (
    "setup.sh",
    "uninstall",
    "onesheet.service",
    "onesheet-kiosk",
    "onesheet-update.service",
)


@dataclass(frozen=True)
class Archive:
    folder: Path
    path: Path
    sha256: str
    version: str


def build_archive(tmp_path: Path, version: str = "1.0.0") -> Archive:
    folder = tmp_path / "archive"
    folder.mkdir(parents=True)
    for name in PACKAGING_FILES:
        source = PACKAGING / name
        if source.exists():
            (folder / name).write_bytes(source.read_bytes())
    (folder / "VERSION").write_text(f"{version}\n", encoding="utf-8", newline="\n")
    requirements = "demo==1.0.0 \\\n    --hash=sha256:abcd\n"
    (folder / "requirements.txt").write_text(requirements, encoding="utf-8", newline="\n")
    wheels = folder / "wheels"
    wheels.mkdir()
    (wheels / f"onesheet-{normalize_version(version)}-py3-none-any.whl").write_bytes(b"wheel")
    (wheels / "demo-1.0.0-py3-none-any.whl").write_bytes(b"demo wheel")
    archive_path = tmp_path / f"onesheet-{version}-arm64.tar.gz"
    with tarfile.open(archive_path, "w:gz") as archive:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                archive.add(path, arcname=path.relative_to(folder).as_posix())
    sha = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    return Archive(folder=folder, path=archive_path, sha256=sha, version=version)


def state_path() -> Path:
    return Path(os.environ[STATE_ENV])


def data_folder(state_file: Path | None = None) -> Path:
    return Path(str(state_path() if state_file is None else state_file) + DATA_SUFFIX)


def calls_file(state_file: Path | None = None) -> Path:
    return Path(str(state_path() if state_file is None else state_file) + CALLS_SUFFIX)


def record_call(name: str, args: list[str]) -> None:
    line = "\t".join([name, *args]) + "\n"
    with calls_file().open("a", encoding="utf-8", newline="\n") as file:
        file.write(line)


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


def apply_overrides(state: dict[str, Any], data: Path, calls: Path) -> dict[str, Any]:
    """Merge the shell commands' state files into the JSON state."""
    _override_service_state(state, data)
    state["sysctl"] = _file_text(data, "sysctl")
    state["rebooted"] = (data / "rebooted").exists()
    _override_packages(state, data)
    pip_text = _file_text(data, "pip_calls") or ""
    state["pip_calls"] = _parse_call_lines(pip_text)
    state["calls"] = _parse_call_lines(calls.read_text(encoding="utf-8")) if calls.exists() else []
    return state


def _write_variables(state: dict[str, Any], data: Path) -> None:
    for key in VARIABLE_KEYS:
        if key in state:
            (data / key).write_text(str(state[key]), encoding="utf-8", newline="\n")
    (data / "sleep_delay").write_text(str(state.get("sleep_delay", 0)), encoding="utf-8")
    version_output = state.get("version_output", normalize_version(str(state.get("version", ""))))
    (data / "version_output").write_text(str(version_output), encoding="utf-8", newline="\n")
    (data / "health_version").write_text(
        str(state.get("health_version", state.get("version", ""))), encoding="utf-8", newline="\n"
    )
    (data / "health_fail_times").write_text(
        str(state.get("health_fail_times", 0)), encoding="utf-8", newline="\n"
    )
    release = state.get("release", {})
    (data / "release_json").write_text(json.dumps(release), encoding="utf-8", newline="\n")
    (data / "release_name").write_text(str(release.get("name", "")), encoding="utf-8", newline="\n")
    (data / "release_sha256").write_text(
        str(release.get("sha256", "")), encoding="utf-8", newline="\n"
    )
    (data / "archive_source").write_text(
        to_msys(str(state.get("archive_source", ""))), encoding="utf-8", newline="\n"
    )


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


def load_state() -> dict[str, Any]:
    for attempt in range(READ_ATTEMPTS):
        try:
            text = state_path().read_text(encoding="utf-8")
            state = cast(dict[str, Any], json.loads(text))
            return apply_overrides(state, data_folder(), calls_file())
        except PermissionError:
            if attempt == READ_ATTEMPTS - 1:
                raise
            time.sleep(STATE_RETRY_SECONDS)
    raise AssertionError("unreachable")


def save_state(state: dict[str, Any]) -> None:
    path = state_path()
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(state), encoding="utf-8")
    for attempt in range(REPLACE_ATTEMPTS):
        try:
            os.replace(temporary, path)
            return
        except PermissionError:
            if attempt == REPLACE_ATTEMPTS - 1:
                raise
            time.sleep(0.01)


def out(*values: object, end: str = "\n") -> None:
    sys.stdout.write(" ".join(str(value) for value in values) + end)


def err(text: str) -> None:
    sys.stderr.write(text + "\n")


def to_msys(value: str) -> str:
    if os.name != "nt":
        return value
    text = Path(value).as_posix()
    if len(text) >= DRIVE_LENGTH and text[1] == ":":
        return "/" + text[0].lower() + text[2:]
    return text


def native_path(value: str) -> Path:
    if os.name == "nt" and len(value) > DRIVE_LENGTH and value.startswith("/") and value[2] == "/":
        return Path(value[1].upper() + ":" + value[2:])
    return Path(value)


def set_blanking(state: dict[str, Any], enabled: bool) -> None:
    path = Path(str(state.get("home", ""))) / ".config" / "labwc" / "autostart"
    if enabled:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8", newline="\n") as file:
            file.write(SWAYIDLE_LINE + "\n")
        return
    if not path.exists():
        return
    lines = [
        line for line in path.read_text(encoding="utf-8").splitlines() if "swayidle" not in line
    ]
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8", newline="\n")


def maybe_fail(state: dict[str, Any], name: str, args: list[str]) -> None:
    joined = " ".join(args)
    for index, rule in enumerate(state.get("fail_next", [])):
        if rule.get("command") != name:
            continue
        if any(part not in joined for part in rule.get("contains", [])):
            continue
        state["fail_next"].pop(index)
        save_state(state)
        err(f"made-up failure in {name}")
        raise SystemExit(int(rule.get("code", 1)))
