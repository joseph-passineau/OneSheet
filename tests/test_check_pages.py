"""Tests for the web page rules."""

from pathlib import Path

import pytest

from tools.check_pages import find_page_problems, is_page_file


@pytest.mark.parametrize(
    "line",
    [
        "heading.innerHTML = title;",
        "list.insertAdjacentHTML('beforeend', title);",
        "<h1>{{ title | safe }}</h1>",
        "// biome-ignore lint: later",
        "test.skip('later', () => {});",
        '<script src="https://example.com/a.js"></script>',
        "<link rel=stylesheet href=//example.com/a.css>",
        "src: url(https://example.com/font.woff2);",
        'import { a } from "https://example.com/a.js";',
    ],
)
def test_forbidden_lines_are_found(line: str) -> None:
    assert len(find_page_problems(line)) == 1


@pytest.mark.parametrize(
    "line",
    [
        "heading.textContent = title;",
        "<h1>{{ title }}</h1>",
        '<script type="module" src="/static/display.js"></script>',
        '<a href="https://www.themoviedb.org/">TMDB</a>',
        'src: url("fonts/BarlowSemiCondensed-Bold.ttf");',
        'import { fitMarquee } from "./marquee.js";',
    ],
)
def test_ordinary_lines_are_accepted(line: str) -> None:
    assert find_page_problems(line) == []


def test_only_application_pages_and_their_tests_are_checked() -> None:
    assert is_page_file(Path("src/onesheet/web/static/display.js"))
    assert is_page_file(Path("tests/web/display.test.js"))
    assert not is_page_file(Path("docs/mockup/mockup.js"))
    assert not is_page_file(Path("src/onesheet/web/app.py"))
