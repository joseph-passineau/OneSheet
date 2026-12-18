"""Private examples are assembled from pieces so this file passes the check itself."""

from pathlib import Path

import pytest

from tools.check_private import find_private_text, is_private_path


@pytest.mark.parametrize(
    "path",
    [
        "onesheet.log",
        "onesheet.log.1",
        "history.db",
        ".env",
        ".env.local",
        "recordings/tv.json",
        "onesheet-probe-1.jsonl",
    ],
)
def test_private_files_are_rejected(path: str) -> None:
    assert is_private_path(Path(path))


@pytest.mark.parametrize("path", ["README.md", "src/onesheet/logs.py", "tests/fixtures/tv.json"])
def test_ordinary_files_are_accepted(path: str) -> None:
    assert not is_private_path(Path(path))


@pytest.mark.parametrize(
    ("kind", "value"),
    [
        ("TMDB key", "0a" * 16),
        ("access token", "eyJ" + "a" * 20 + "." + "b" * 20),
        ("home network address", ".".join(["192", "168", "1", "20"])),
        ("hardware address", ":".join(["a4"] * 6)),
        ("device identifier", "-".join(["1234abcd", "1234", "1234", "1234", "1234567890ab"])),
    ],
)
def test_private_text_is_reported_without_its_value(kind: str, value: str) -> None:
    assert find_private_text(f"first line\nvalue={value}") == [f"line 2: {kind}"]


def test_made_up_fixture_values_are_accepted() -> None:
    text = "192.0.2.10 00000000-0000-0000-0000-000000000001"
    assert find_private_text(text) == []
