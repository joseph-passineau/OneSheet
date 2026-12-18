"""Look for unwanted text in the files that could be committed."""

import re
import subprocess
from collections.abc import Mapping
from pathlib import Path


def list_committable_files() -> list[Path]:
    command = ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
    output = subprocess.run(command, capture_output=True, encoding="utf-8", check=True).stdout
    return [path for name in output.split("\0") if name and (path := Path(name)).is_file()]


def find_patterns(text: str, patterns: Mapping[str, re.Pattern[str]]) -> list[str]:
    """Describe each match by kind and line, without repeating the text that matched."""
    return [
        f"line {number}: {kind}"
        for number, line in enumerate(text.splitlines(), start=1)
        for kind, pattern in patterns.items()
        if pattern.search(line)
    ]


def report(problems: list[str]) -> int:
    """Print the problems and return the exit code."""
    for problem in problems:
        print(problem)
    return int(bool(problems))
