"""Check release tags and read their notes from CHANGELOG.md."""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Sequence
from pathlib import Path

TAG_PATTERN = re.compile(r"^v(\d+\.\d+\.\d+)(-[0-9A-Za-z.-]+)?$")
HEADING_PATTERN = re.compile(r"^##\s+\[?([^\]\s]+)\]?(?:\s+-\s+.*)?\s*$")


class ReleaseTagError(ValueError):
    """The release tag or its changelog section is missing or wrong."""


def validate_tag(tag: str) -> str:
    """Return the version of a stable or trial release tag."""
    match = TAG_PATTERN.match(tag.strip())
    if match is None:
        raise ReleaseTagError(f"The tag {tag!r} must look like v1.2.3 or v1.2.3-rc1.")
    return match.group(1) + (match.group(2) or "")


def version_from_tag(tag: str) -> str:
    return validate_tag(tag)


def is_trial_tag(tag: str) -> bool:
    return "-" in validate_tag(tag)


def notes_for_tag(changelog_text: str, tag: str) -> str:
    """Return the changelog section of the version named by the tag."""
    version = validate_tag(tag)
    lines = changelog_text.splitlines()
    start: int | None = None
    for index, line in enumerate(lines):
        match = HEADING_PATTERN.match(line)
        if match is not None and match.group(1) == version:
            start = index + 1
            break
    if start is None:
        raise ReleaseTagError(f"CHANGELOG.md has no section for {version}.")
    end = len(lines)
    for index in range(start, len(lines)):
        if HEADING_PATTERN.match(lines[index]) is not None:
            end = index
            break
    notes = "\n".join(lines[start:end]).strip()
    if not notes:
        raise ReleaseTagError(f"The CHANGELOG.md section for {version} is empty.")
    return notes + "\n"


def write_notes(
    tag: str,
    changelog_path: Path,
    notes_path: Path,
    github_output: Path | None = None,
) -> str:
    notes = notes_for_tag(changelog_path.read_text(encoding="utf-8"), tag)
    notes_path.write_text(notes, encoding="utf-8", newline="\n")
    if github_output is not None:
        lines = [
            f"version={version_from_tag(tag)}",
            f"trial={'true' if is_trial_tag(tag) else 'false'}",
        ]
        with github_output.open("a", encoding="utf-8", newline="\n") as file:
            file.write("\n".join(lines) + "\n")
    return notes


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m tools.release_notes",
        description="Check a release tag and write the release notes from CHANGELOG.md.",
    )
    parser.add_argument("--tag", required=True)
    parser.add_argument("--changelog", type=Path, required=True)
    parser.add_argument("--notes-file", type=Path, required=True)
    parser.add_argument("--github-output", type=Path, default=None)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        write_notes(args.tag, args.changelog, args.notes_file, args.github_output)
    except (OSError, ReleaseTagError) as error:
        sys.stderr.write(f"{error}\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
