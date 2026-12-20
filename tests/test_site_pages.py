"""Tests for the user guide site, its workflow and its page rules."""

from __future__ import annotations

import re
from pathlib import Path

from tools.check_pages import EXPECTED_INSTALL_COMMAND, site_problems

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
WORKFLOW = ROOT / ".github" / "workflows" / "site.yml"
ACTION_USE = re.compile(r"uses:\s*([^\s@]+)@([0-9a-f]{40})\b")
PAGES = {
    "index.md": "OneSheet",
    "what-you-need.md": "What you need",
    "install.md": "Install",
    "first-setup.md": "First setup",
    "every-day.md": "Every day",
    "settings.md": "Settings",
    "updates.md": "Updates",
    "if-something-is-wrong.md": "If something is wrong",
    "privacy.md": "Privacy",
}


def _make_site(tmp_path: Path) -> Path:
    site = tmp_path / "site"
    (site / "_layouts").mkdir(parents=True)
    (site / "assets" / "images").mkdir(parents=True)
    (site / "assets" / "images" / "picture.svg").write_text("<svg/>", encoding="utf-8")
    layout = (
        "<a href=\"{{ '/' | relative_url }}\">OneSheet</a>\n"
        "<a href=\"{{ '/other.html' | relative_url }}\">Other</a>\n"
        '<img src="{{ \'assets/images/picture.svg\' | relative_url }}" alt="A picture">\n'
    )
    (site / "_layouts" / "default.html").write_text(layout, encoding="utf-8")
    (site / "index.md").write_text(
        "---\nlayout: default\ntitle: OneSheet\n---\n# OneSheet\n"
        '[Other](other.html#a-title)\n<img src="assets/images/picture.svg" alt="Shown">\n',
        encoding="utf-8",
    )
    (site / "other.md").write_text(
        "---\nlayout: default\ntitle: Other\n---\n# A title\n", encoding="utf-8"
    )
    (site / "install.md").write_text(
        f"---\nlayout: default\ntitle: Install\n---\n```sh\n{EXPECTED_INSTALL_COMMAND}\n```\n",
        encoding="utf-8",
    )
    layout += "<a href=\"{{ '/install.html' | relative_url }}\">Install</a>\n"
    (site / "_layouts" / "default.html").write_text(layout, encoding="utf-8")
    return site


def test_the_guide_site_has_no_page_problems() -> None:
    assert site_problems(SITE) == []


def test_the_site_pages_and_titles_exist() -> None:
    pages = {path.name: path for path in SITE.glob("*.md")}
    for name, title in PAGES.items():
        assert name in pages
        text = pages[name].read_text(encoding="utf-8")
        assert f"title: {title}" in text
    assert (SITE / "install.sh").is_file()
    assert "Install it" in (SITE / "index.md").read_text(encoding="utf-8")
    assert "Netflix" in (SITE / "every-day.md").read_text(encoding="utf-8")
    assert "live demo" in (SITE / "index.md").read_text(encoding="utf-8").lower()


def test_the_guide_needs_the_right_boards_and_explains_the_desktop_command() -> None:
    needed = (SITE / "what-you-need.md").read_text(encoding="utf-8")
    assert "Raspberry Pi 3, 4 or 5" in needed
    assert "Zero 2 W" not in needed
    assert "1 GB" not in needed
    wrong = (SITE / "if-something-is-wrong.md").read_text(encoding="utf-8")
    assert "To see the desktop" in wrong
    assert "~/.local/share/onesheet/current/onesheet-kiosk --exit" in wrong


def test_the_guide_demo_hides_the_classic_theme_choice() -> None:
    index = (SITE / "index.md").read_text(encoding="utf-8")
    assert 'src="demo/index.html?guide"' in index
    mockup = (ROOT / "docs" / "mockup" / "mockup.js").read_text(encoding="utf-8")
    assert 'options.has("guide")' in mockup
    assert 'option[value="classic"]' in mockup
    css = (ROOT / "docs" / "mockup" / "controls.css").read_text(encoding="utf-8")
    assert ".controls [hidden]" in css


def test_the_site_has_the_tmdb_notice_and_no_outside_files() -> None:
    layout = (SITE / "_layouts" / "default.html").read_text(encoding="utf-8")
    assert "This application uses TMDB and the TMDB APIs but is not endorsed" in layout
    assert "assets/images/tmdb-logo.svg" in layout
    css = (SITE / "assets" / "site.css").read_text(encoding="utf-8")
    assert "#0b0a09" in css
    assert "@import" not in css and "http" not in css
    assert "<script" not in layout
    for path in [SITE / "_layouts" / "default.html", *(SITE / "assets").rglob("*.css")]:
        text = path.read_text(encoding="utf-8")
        assert "@font-face" not in text
        assert "counter" not in text


def test_the_rules_find_broken_page_links_titles_pictures_and_command(
    tmp_path: Path,
) -> None:
    site = _make_site(tmp_path)
    assert site_problems(site) == []

    (site / "index.md").write_text(
        "---\nlayout: default\ntitle: OneSheet\n---\n"
        "[Gone](gone.html)\n[Bad anchor](other.html#missing)\n"
        "![missing](assets/images/missing.svg)\n"
        '<img src="assets/images/picture.svg">\n',
        encoding="utf-8",
    )
    problems = site_problems(site)
    assert any("missing page gone.html" in item for item in problems)
    assert any("missing title #missing" in item for item in problems)
    assert any("picture without a description" in item for item in problems)
    assert any("missing picture assets/images/missing.svg" in item for item in problems)

    (site / "other.md").write_text(
        "---\nlayout: default\ntitle: Different\n---\n# A title\n", encoding="utf-8"
    )
    assert any("is not the title" in item for item in site_problems(site))

    (site / "install.md").write_text(
        "---\nlayout: default\ntitle: Install\n---\nRun curl somewhere.\n",
        encoding="utf-8",
    )
    assert any("installer command" in item for item in site_problems(site))


def test_the_site_workflow_builds_on_pull_requests_and_publishes_only_main() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "actions/jekyll-build-pages@" in text
    assert "cp -r docs/mockup/. site/demo/" in text
    assert "source: ./site" in text
    assert "actions/upload-pages-artifact@" in text
    assert "actions/deploy-pages@" in text
    assert "if: github.event_name == 'push' && github.ref == 'refs/heads/main'" in text
    assert "branches: [main]" in text
    assert "pull_request:" in text
    assert "workflow_dispatch:" in text
    uses = [line.strip() for line in text.splitlines() if "uses:" in line]
    assert uses
    for line in uses:
        assert ACTION_USE.search(line), line
