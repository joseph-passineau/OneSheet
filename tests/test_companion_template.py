"""Tests for the companion template's screens and links."""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path

TEMPLATE = (
    Path(__file__).resolve().parent.parent
    / "src"
    / "onesheet"
    / "web"
    / "templates"
    / "companion.html"
)
INSTRUCTION_PLACES = 2


class _CompanionParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.screens: set[str] = set()
        self.hash_links: list[str] = []
        self.history_hash_links: list[str] = []
        self.current_screen: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "section" and values.get("data-screen") is not None:
            self.current_screen = values["data-screen"]
            assert self.current_screen is not None
            self.screens.add(self.current_screen)
        if tag == "a":
            href = values.get("href")
            if href is not None and href.startswith("#"):
                self.hash_links.append(href)
                if self.current_screen == "settings-history":
                    self.history_hash_links.append(href)

    def handle_endtag(self, tag: str) -> None:
        if tag == "section":
            self.current_screen = None


def test_setup_and_settings_name_the_api_read_access_token_and_how_to_get_it() -> None:
    html = TEMPLATE.read_text(encoding="utf-8")
    assert "You need your own API Read Access Token." in html
    assert '<label class="field">API Read Access Token <input class="setup-key"' in html
    assert "<h2>API Read Access Token</h2>" in html
    for instruction in (
        "Create a free account on themoviedb.org.",
        "open <b>API</b> and ask for access.",
        "Copy the <b>API Read Access Token</b>, the longer of the two codes, and paste it below.",
    ):
        assert html.count(instruction) == INSTRUCTION_PLACES


def test_every_hash_link_and_every_screen_name_has_its_screen() -> None:
    parser = _CompanionParser()
    parser.feed(TEMPLATE.read_text(encoding="utf-8"))
    assert parser.screens
    for href in parser.hash_links:
        assert href[1:] in parser.screens
    assert "settings-history-clear" in parser.screens
    assert "#settings-history-clear" in parser.history_hash_links
