"""Stop private data from an installed app from reaching this public repository."""

import re
import sys
from pathlib import Path

from tools.scanning import find_patterns, list_committable_files, report

PRIVATE_SUFFIXES = {".log", ".db", ".sqlite", ".sqlite3"}
PRIVATE_FOLDERS = {"recordings", "logs"}
PRIVATE_NAME_STARTS = (".env", "onesheet-probe-")

PRIVATE_PATTERNS = {
    "TMDB key": re.compile(r"\b[0-9a-f]{32}\b"),
    "access token": re.compile(r"\beyJ[\w-]{10,}\.[\w-]{10,}"),
    "home network address": re.compile(
        r"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b"
    ),
    "hardware address": re.compile(r"\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b", re.IGNORECASE),
    # Made-up identifiers start with eight zeros, so fixtures can use them.
    "device identifier": re.compile(
        r"\b(?!0{8}-)[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b", re.IGNORECASE
    ),
}


def is_private_path(path: Path) -> bool:
    return (
        bool(PRIVATE_SUFFIXES.intersection(path.suffixes))
        or path.name.startswith(PRIVATE_NAME_STARTS)
        or bool(PRIVATE_FOLDERS.intersection(path.parts[:-1]))
    )


def find_private_text(text: str) -> list[str]:
    return find_patterns(text, PRIVATE_PATTERNS)


def find_problems(path: Path) -> list[str]:
    if is_private_path(path):
        return [f"{path}: private file type or folder"]
    text = path.read_text(encoding="utf-8", errors="ignore")
    return [f"{path}, {problem}" for problem in find_private_text(text)]


def main() -> int:
    return report([problem for path in list_committable_files() for problem in find_problems(path)])


if __name__ == "__main__":
    sys.exit(main())
