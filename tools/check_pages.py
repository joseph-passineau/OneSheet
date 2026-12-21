"""Check rules for web pages and the user guide site."""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path

from tools.scanning import find_patterns, list_committable_files, report

PAGE_SUFFIXES = {".html", ".js", ".css"}
PAGE_FOLDERS = (Path("src"), Path("tests/web"))
SITE_FOLDER = Path("site")
EXPECTED_INSTALL_COMMAND = (
    "curl -fsSL https://joseph-passineau.github.io/OneSheet/install.sh | bash"
)
GENERATED_SITE_PAGES = frozenset({"demo/index.html"})
LINK_PATTERN = re.compile(r"(?<!!)\[([^\]]*)\]\(([^)]+)\)")
IMAGE_PATTERN = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)")
IMG_TAG_PATTERN = re.compile(r"<img\b[^>]*>", re.IGNORECASE)
ATTR_PATTERN = re.compile(r"""(\w+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
HEADING_PATTERN = re.compile(r"^(#{1,6})\s+(.+?)\s*#*$", re.MULTILINE)
HTML_HEADING_PATTERN = re.compile(r"<h([1-6])\b[^>]*>(.*?)</h\1>", re.DOTALL | re.IGNORECASE)
LIQUID_LINK_PATTERN = re.compile(
    r"""<a[^>]+href="\{\{\s*'([^']+)'\s*\|\s*relative_url\s*\}\}"[^>]*>(.*?)</a>""",
    re.DOTALL,
)
LIQUID_SRC_PATTERN = re.compile(r"\{\{\s*'([^']+)'\s*\|\s*relative_url\s*\}\}")
TAG_PATTERN = re.compile(r"<[^>]+>")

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


@dataclass(frozen=True)
class SitePage:
    title: str
    body: str
    headings: frozenset[str]


def is_page_file(path: Path) -> bool:
    in_folder = any(path.is_relative_to(folder) for folder in PAGE_FOLDERS)
    return in_folder and path.suffix in PAGE_SUFFIXES


def find_page_problems(text: str) -> list[str]:
    return find_patterns(text, PAGE_PATTERNS)


def _heading_slug(text: str) -> str:
    cleaned = re.sub(r"[^\w\s-]", "", text.strip().lower())
    return re.sub(r"[\s-]+", "-", cleaned).strip("-")


def _front_matter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---"):
        return {}, text
    lines = text.splitlines()
    values: dict[str, str] = {}
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            return values, "\n".join(lines[index + 1 :])
        key, separator, value = lines[index].partition(":")
        if separator:
            values[key.strip()] = value.strip().strip("\"'")
    return values, text


def _read_site_pages(site: Path) -> dict[str, SitePage]:
    pages: dict[str, SitePage] = {}
    for path in sorted(site.glob("*.md")):
        front, body = _front_matter(path.read_text(encoding="utf-8"))
        title = front.get("title", "").strip()
        headings = {_heading_slug(match.group(2)) for match in HEADING_PATTERN.finditer(body)}
        headings.update(
            _heading_slug(TAG_PATTERN.sub("", match.group(2)))
            for match in HTML_HEADING_PATTERN.finditer(body)
        )
        pages[path.stem] = SitePage(title=title, body=body, headings=frozenset(headings))
    return pages


def _local_target(site: Path, raw: str) -> tuple[Path | None, str]:
    value = raw.split("#", 1)[0].split("?", 1)[0].strip()
    while value.startswith("./"):
        value = value[2:]
    if value.startswith("/"):
        value = value[1:]
    if value in ("", "/"):
        return None, ""
    if value.endswith("/"):
        value += "index.html"
    return site / value, value


def _page_stem(value: str) -> str:
    path = Path(value)
    if path.name == "index.html":
        return path.parent.name if path.parent != Path(".") else "index"
    return path.stem


def _link_problem(site: Path, pages: dict[str, SitePage], stem: str, target: str) -> list[str]:
    if target.startswith(("http://", "https://", "mailto:")):
        return []
    path_part, _, anchor = target.partition("#")
    target_stem = stem
    problem: str | None = None
    if path_part:
        _, cleaned = _local_target(site, path_part)
        if cleaned in GENERATED_SITE_PAGES:
            return []
        if cleaned.endswith(".html"):
            target_stem = _page_stem(cleaned)
            if target_stem not in pages:
                problem = f"site/{stem}.md, link to missing page {path_part}"
        elif not (site / cleaned).is_file():
            problem = f"site/{stem}.md, link to missing file {path_part}"
    if problem is None and anchor and anchor not in pages[target_stem].headings:
        problem = f"site/{stem}.md, link to missing title #{anchor} in {target_stem}"
    return [] if problem is None else [problem]


def _check_links(site: Path, pages: dict[str, SitePage]) -> list[str]:
    problems: list[str] = []
    for stem, page in pages.items():
        for match in LINK_PATTERN.finditer(page.body):
            problems.extend(_link_problem(site, pages, stem, match.group(2).strip()))
    return problems


def _image_problems(site: Path, owner: Path, text: str, *, markdown: bool) -> list[str]:
    problems: list[str] = []
    pictures: list[tuple[str, str]] = []
    if markdown:
        pictures.extend((match.group(1), match.group(2)) for match in IMAGE_PATTERN.finditer(text))
    for tag in IMG_TAG_PATTERN.finditer(text):
        attrs: dict[str, str] = {}
        for match in ATTR_PATTERN.finditer(tag.group(0)):
            attrs[match.group(1)] = match.group(2) if match.group(2) is not None else match.group(3)
        pictures.append((attrs.get("alt", ""), attrs.get("src", "")))
    for alt, source in pictures:
        if not alt.strip():
            problems.append(f"{owner}, picture without a description: {source}")
        liquid = LIQUID_SRC_PATTERN.search(source)
        value = liquid.group(1) if liquid else source
        if value.startswith(("http://", "https://", "//")):
            problems.append(f"{owner}, picture from another site: {value}")
            continue
        if not (site / value.lstrip("/")).is_file():
            problems.append(f"{owner}, missing picture {value}")
    return problems


def _layout_problems(site: Path, pages: dict[str, SitePage]) -> list[str]:
    problems: list[str] = []
    linked: set[str] = set()
    for layout in sorted((site / "_layouts").glob("*.html")):
        text = layout.read_text(encoding="utf-8")
        problems.extend(_image_problems(site, layout, text, markdown=False))
        for match in LIQUID_LINK_PATTERN.finditer(text):
            href = match.group(1).strip()
            text_title = TAG_PATTERN.sub("", match.group(2)).strip()
            stem = "index" if href == "/" else _page_stem(href.lstrip("/"))
            if stem not in pages:
                problems.append(f"{layout}, navigation link to missing page {href}")
                continue
            linked.add(stem)
            if text_title != pages[stem].title:
                problems.append(
                    f"{layout}, navigation text {text_title!r} is not the title "
                    f"{pages[stem].title!r}"
                )
    for stem in pages:
        if stem not in linked:
            problems.append(f"site/{stem}.md, page is not linked from the layout")
    return problems


def site_problems(site: Path = SITE_FOLDER) -> list[str]:
    """Check the guide's pages, titles, links, pictures and install command."""
    if not site.is_dir():
        return []
    pages = _read_site_pages(site)
    problems: list[str] = []
    for stem, page in pages.items():
        owner = site / f"{stem}.md"
        if not page.title:
            problems.append(f"{owner}, page has no title")
        problems.extend(_image_problems(site, owner, page.body, markdown=True))
    problems.extend(_check_links(site, pages))
    problems.extend(_layout_problems(site, pages))
    install = pages.get("install")
    if install is not None and EXPECTED_INSTALL_COMMAND not in install.body:
        problems.append(f"{site / 'install.md'}, the guide does not have the installer command")
    return problems


def main() -> int:
    problems = [
        f"{path}, {problem}"
        for path in list_committable_files()
        if is_page_file(path)
        for problem in find_page_problems(path.read_text(encoding="utf-8"))
    ]
    problems.extend(site_problems())
    return report(problems)


if __name__ == "__main__":
    sys.exit(main())
