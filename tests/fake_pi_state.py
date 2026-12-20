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

from fake_pi_overrides import apply_overrides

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
