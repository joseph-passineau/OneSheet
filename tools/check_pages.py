"""Check rules for web pages that Biome has no rule for."""

import re
import sys
from pathlib import Path

from tools.scanning import find_patterns, list_committable_files, report

PAGE_SUFFIXES = {".html", ".js", ".css"}
PAGE_FOLDERS = (Path("src"), Path("tests/web"))

PAGE_PATTERNS = {
    "text written as HTML, use textContent": re.compile(
        r"\b(?:innerHTML|outerHTML|insertAdjacentHTML|document\.write)\b"
    ),
    "template escaping turned off": re.compile(r"\|\s*safe\b|\bautoescape\s+false\b"),
    "check turned off": re.compile(r"biome-ignore|\.(?:skip|todo|only)\("),
    "file loaded from another site": re.compile(
        r"""<(?:script|link|img|iframe)\b[^>]*(?:src|href)\s*=\s*["']?(?:https?:)?//"""
        r"""|(?:url\(|\bfrom\s|\bimport\s*\(?)\s*["']?(?:https?:)?//""",
        re.IGNORECASE,
    ),
}


def is_page_file(path: Path) -> bool:
    in_folder = any(path.is_relative_to(folder) for folder in PAGE_FOLDERS)
    return in_folder and path.suffix in PAGE_SUFFIXES


def find_page_problems(text: str) -> list[str]:
    return find_patterns(text, PAGE_PATTERNS)


def main() -> int:
    return report(
        [
            f"{path}, {problem}"
            for path in list_committable_files()
            if is_page_file(path)
            for problem in find_page_problems(path.read_text(encoding="utf-8"))
        ]
    )


if __name__ == "__main__":
    sys.exit(main())
