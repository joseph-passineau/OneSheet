"""Version, platform and wheel checks for a OneSheet release."""

from __future__ import annotations

import platform
import re
import sys
import tomllib
from collections.abc import Sequence
from pathlib import Path

from onesheet.version import normalize_version

DEBIAN_VERSION = "13"
SUPPORTED_MACHINES = frozenset({"aarch64", "arm64"})
WHEEL_SUFFIX = ".whl"
REQUIREMENT_PATTERN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;\\]+)")
WHEEL_PATTERN = re.compile(r"^([A-Za-z0-9._]+)-([^-]+)-")
NORMALIZE_PATTERN = re.compile(r"[-_.]+")


class ReleaseError(RuntimeError):
    """A problem that stops the release archive from being made."""


def normalize_name(name: str) -> str:
    """Return the normalized package name used by wheel filenames."""
    return NORMALIZE_PATTERN.sub("-", name).lower()


def read_pyproject_version(root: Path) -> str:
    """Read the one version written in pyproject.toml."""
    path = root / "pyproject.toml"
    try:
        document = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise ReleaseError(f"Could not read {path}: {error}") from None
    version = document.get("project", {}).get("version")
    if not isinstance(version, str) or not version.strip():
        raise ReleaseError(f"{path} has no project version.")
    return version.strip()


def check_versions(tag: str | None, pyproject_version: str, version_text: str) -> None:
    """Stop when the tag, pyproject.toml and VERSION do not say the same version."""
    version = pyproject_version.strip()
    written = version_text.strip()
    if normalize_version(written) != normalize_version(version):
        raise ReleaseError(
            f"VERSION says {written or 'nothing'}, but pyproject.toml says {version}."
        )
    if tag is not None:
        tag_version = tag.removeprefix("v")
        if normalize_version(tag_version) != normalize_version(version):
            raise ReleaseError(f"The tag says {tag_version}, but pyproject.toml says {version}.")


def parse_os_release(text: str) -> dict[str, str]:
    """Read the simple KEY=value lines of /etc/os-release."""
    values: dict[str, str] = {}
    for line in text.splitlines():
        key, separator, value = line.partition("=")
        if not separator or key.startswith("#"):
            continue
        values[key.strip()] = value.strip().strip("\"'")
    return values


def _system_os_release() -> str:
    try:
        return Path("/etc/os-release").read_text(encoding="utf-8")
    except OSError:
        return ""


def check_build_system(
    system: str | None = None,
    machine: str | None = None,
    os_release: str | None = None,
) -> None:
    """Allow building only on Debian 13 for 64-bit ARM, like the Raspberry Pi."""
    chosen_system = sys.platform if system is None else system
    chosen_machine = platform.machine() if machine is None else machine
    text = _system_os_release() if os_release is None else os_release
    release = parse_os_release(text)
    debian = release.get("ID") == "debian" and (
        release.get("VERSION_ID") == DEBIAN_VERSION or release.get("VERSION_CODENAME") == "trixie"
    )
    if (
        not chosen_system.lower().startswith("linux")
        or chosen_machine not in SUPPORTED_MACHINES
        or not debian
    ):
        raise ReleaseError("Build releases on Debian 13 for 64-bit ARM.")


def requirement_pins(requirements_text: str) -> list[tuple[str, str]]:
    """Return each package and exact version of a uv export."""
    pins: list[tuple[str, str]] = []
    for line in requirements_text.splitlines():
        match = REQUIREMENT_PATTERN.match(line.strip())
        if match is not None:
            pins.append((match.group(1), match.group(2)))
    return pins


def wheel_pins(wheel_names: Sequence[str]) -> set[tuple[str, str]]:
    """Return the normalized package and version pairs of wheel files."""
    pins: set[tuple[str, str]] = set()
    for name in wheel_names:
        if not name.endswith(WHEEL_SUFFIX):
            continue
        match = WHEEL_PATTERN.match(name)
        if match is None:
            continue
        version = normalize_version(match.group(2).replace("_", "-"))
        pins.add((normalize_name(match.group(1)), version))
    return pins


def ensure_ready_made_wheels(
    folder: Path,
    requirements_text: str,
    version: str,
) -> None:
    """Refuse a package without a ready-made wheel for this system."""
    expected = requirement_pins(requirements_text)
    expected.append(("onesheet", version))
    available = wheel_pins([path.name for path in folder.glob(f"*{WHEEL_SUFFIX}")])
    for name, pinned in expected:
        normalized = normalize_version(pinned.replace("_", "-"))
        if (normalize_name(name), normalized) not in available:
            raise ReleaseError(
                f"{name} {pinned} has no ready-made wheel for Python 3.13 on 64-bit ARM."
            )
