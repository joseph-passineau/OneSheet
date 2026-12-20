"""The installed OneSheet version, read from the package metadata."""

from __future__ import annotations

import re
import sys
from collections.abc import Sequence
from importlib.metadata import PackageNotFoundError, version

VERSION_PATTERN = re.compile(
    r"^v?(?P<release>\d+(?:\.\d+)*)"
    r"(?:[-_.]?(?P<pre>alpha|beta|preview|pre|rc|a|b|c)[-_.]?(?P<number>\d+))?$",
    re.IGNORECASE,
)
PRE_ALIASES = {"alpha": "a", "beta": "b", "c": "rc", "pre": "rc", "preview": "rc"}
REQUIRED_ARGUMENTS = 2


def normalize_version(version_text: str) -> str:
    """Return the Python package version form: 1.0.0-rc1 becomes 1.0.0rc1."""
    match = VERSION_PATTERN.fullmatch(version_text.strip())
    if match is None:
        return version_text.strip()
    release = ".".join(str(int(part)) for part in match.group("release").split("."))
    pre = match.group("pre")
    if pre is None:
        return release
    label = PRE_ALIASES.get(pre.lower(), pre.lower())
    return f"{release}{label}{int(match.group('number'))}"


def version_parts(version_text: str) -> tuple[tuple[int, ...], bool] | None:
    """Return the release numbers and whether this is a trial version."""
    match = VERSION_PATTERN.fullmatch(version_text.strip())
    if match is None:
        return None
    release = tuple(int(part) for part in match.group("release").split("."))
    return release, match.group("pre") is not None


def versions_match(first: str, second: str) -> bool:
    """Say whether two version strings mean the same release."""
    if version_parts(first) is None or version_parts(second) is None:
        return False
    return normalize_version(first) == normalize_version(second)


def package_version() -> str:
    """Return the version written in pyproject.toml when the package was installed."""
    try:
        return version("onesheet")
    except PackageNotFoundError:
        return "unknown"


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != REQUIRED_ARGUMENTS:
        sys.stderr.write("Use: python -m onesheet.version VERSION OTHER\n")
        return REQUIRED_ARGUMENTS
    return 0 if versions_match(args[0], args[1]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
