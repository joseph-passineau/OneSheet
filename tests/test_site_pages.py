"""Tests for the user guide site, its workflow and its page rules."""

from __future__ import annotations

import re
import struct
from pathlib import Path

from tools.check_pages import EXPECTED_INSTALL_COMMAND, site_problems
from tools.scanning import list_committable_files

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


def test_the_home_page_does_not_show_the_live_demo() -> None:
    index = (SITE / "index.md").read_text(encoding="utf-8")
    assert "Meet the live demo." not in index
    assert "demo/index.html" not in index
    assert 'href="#live-demo"' not in index


def test_the_guide_needs_the_right_boards_and_explains_the_desktop_command() -> None:
    needed = (SITE / "what-you-need.md").read_text(encoding="utf-8")
    assert "Raspberry Pi 3, 4 or 5" in needed
    assert "Zero 2 W" not in needed
    assert "1 GB" not in needed
    wrong = (SITE / "if-something-is-wrong.md").read_text(encoding="utf-8")
    assert "To see the desktop" in wrong
    assert "~/.local/share/onesheet/current/onesheet-kiosk --exit" in wrong


def test_the_install_page_says_the_script_asks_to_restart() -> None:
    install = (SITE / "install.md").read_text(encoding="utf-8")
    setup = (ROOT / "packaging" / "setup.sh").read_text(encoding="utf-8")
    assert "Restart now? [y/N]" in setup
    assert "Restart now? [y/N]" in install
    assert "sudo reboot" in install


def test_the_mockup_can_hide_the_classic_theme_choice() -> None:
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


SCREENSHOTS = (
    ("display-modern.png", 540, 960),
    ("display-classic.png", 540, 960),
    ("display-setup.png", 540, 960),
    ("display-idle.png", 540, 960),
    ("companion.png", 430, 932),
    ("companion-setup.png", 430, 932),
    ("companion-settings.png", 430, 932),
)


def _png_size(path: Path) -> tuple[int, int]:
    header = path.read_bytes()[:24]
    assert header[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", header[16:24])


def test_the_guide_shows_real_screenshots_in_tv_and_phone_frames() -> None:
    images = SITE / "assets" / "images"
    for name, width, height in SCREENSHOTS:
        path = images / name
        assert path.is_file(), name
        assert _png_size(path) == (width, height)
    index = (SITE / "index.md").read_text(encoding="utf-8")
    assert "assets/images/display-modern.png" in index
    assert "assets/images/companion.png" in index
    assert 'class="tv-frame' in index
    assert 'class="phone-frame' in index
    setup = (SITE / "first-setup.md").read_text(encoding="utf-8")
    assert "assets/images/display-setup.png" in setup
    assert "assets/images/companion-setup.png" in setup
    css = (SITE / "assets" / "site.css").read_text(encoding="utf-8")
    assert _png_size(images / "tv-frame.png") == (725, 1243)
    assert 'url("images/tv-frame.png")' in css
    for selector in (
        ".tv-frame",
        ".phone-frame",
        ".callout",
        ".callout--info",
        ".callout--warning",
    ):
        assert selector in css


def test_every_instruction_page_has_alert_or_info_cards() -> None:
    instruction_pages = (
        "what-you-need.md",
        "install.md",
        "first-setup.md",
        "every-day.md",
        "settings.md",
        "updates.md",
        "if-something-is-wrong.md",
        "privacy.md",
    )
    kinds: set[str] = set()
    for name in instruction_pages:
        text = (SITE / name).read_text(encoding="utf-8")
        assert 'class="callout' in text, name
        for kind in ("info", "tip", "warning", "danger"):
            if f"callout--{kind}" in text:
                kinds.add(kind)
    assert {"info", "warning"} <= kinds


def test_the_project_uses_no_em_dash() -> None:
    em_dash = "\u2014"
    suffixes = {
        ".md",
        ".html",
        ".css",
        ".js",
        ".py",
        ".yml",
        ".yaml",
        ".toml",
        ".json",
        ".txt",
        ".sh",
    }
    offenders = [
        str(path)
        for path in list_committable_files()
        if path.suffix.lower() in suffixes and em_dash in path.read_text(encoding="utf-8")
    ]
    assert offenders == []


def test_site_links_can_target_headings_written_as_html(tmp_path: Path) -> None:
    site = _make_site(tmp_path)
    (site / "index.md").write_text(
        "---\nlayout: default\ntitle: OneSheet\n---\n# OneSheet\n"
        "[Jump](other.html#an-html-title)\n",
        encoding="utf-8",
    )
    (site / "other.md").write_text(
        "---\nlayout: default\ntitle: Other\n---\n<h2>An HTML title</h2>\n",
        encoding="utf-8",
    )
    assert site_problems(site) == []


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
