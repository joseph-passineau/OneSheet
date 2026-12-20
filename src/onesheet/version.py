"""The installed OneSheet version, read from the package metadata."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version


def package_version() -> str:
    """Return the version written in pyproject.toml when the package was installed."""
    try:
        return version("onesheet")
    except PackageNotFoundError:
        return "unknown"
