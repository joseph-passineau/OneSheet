"""Tests for release tags, changelog notes and the release workflow."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tools.release_notes import (
    ReleaseTagError,
    is_trial_tag,
    main,
    notes_for_tag,
    validate_tag,
)

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "release.yml"
ACTION_USE = re.compile(r"uses:\s*([^\s@]+)@([0-9a-f]{40})\b")
CHANGELOG = """# Changelog

## 1.0.0 - 2026-12-20

The first version.

- Faster buttons.

## 1.0.0-rc1

A trial.

- Try it.
"""


def test_tags_are_stable_or_trial_versions_only() -> None:
    assert validate_tag("v1.0.0") == "1.0.0"
    assert validate_tag("v1.0.0-rc1") == "1.0.0-rc1"
    assert is_trial_tag("v1.0.0-rc1") is True
    assert is_trial_tag("v1.0.0") is False
    for tag in ("1.0.0", "v1.0", "v1.0.0.0", "main", "v1.0.0+build", ""):
        with pytest.raises(ReleaseTagError):
            validate_tag(tag)


def test_notes_are_chosen_for_the_release_version() -> None:
    assert notes_for_tag(CHANGELOG, "v1.0.0") == ("The first version.\n\n- Faster buttons.\n")
    assert notes_for_tag(CHANGELOG, "v1.0.0-rc1") == "A trial.\n\n- Try it.\n"
    with pytest.raises(ReleaseTagError, match="no section"):
        notes_for_tag(CHANGELOG, "v2.0.0")
    with pytest.raises(ReleaseTagError, match="empty"):
        notes_for_tag("# Changelog\n\n## 2.0.0\n\n## 3.0.0\n", "v2.0.0")


def test_the_command_writes_notes_and_trial_output(tmp_path: Path) -> None:
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_text(CHANGELOG, encoding="utf-8")
    notes = tmp_path / "notes.txt"
    output = tmp_path / "github-output.txt"
    assert (
        main(
            [
                "--tag",
                "v1.0.0-rc1",
                "--changelog",
                str(changelog),
                "--notes-file",
                str(notes),
                "--github-output",
                str(output),
            ]
        )
        == 0
    )
    assert notes.read_text(encoding="utf-8") == "A trial.\n\n- Try it.\n"
    assert output.read_text(encoding="utf-8").splitlines() == [
        "version=1.0.0-rc1",
        "trial=true",
    ]
    missing = main(["--tag", "v9.9.9", "--changelog", str(changelog), "--notes-file", str(notes)])
    assert missing == 1


def test_the_release_workflow_publishes_only_after_every_job() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    assert text.count("contents: write") == 1
    publish_at = text.index("  publish:")
    assert "contents: write" in text[publish_at:]
    assert "contents: write" not in text[:publish_at]
    assert "needs: [tag, checks, arm-tests]" in text
    assert "needs: [tag, build]" in text
    assert "uses: ./.github/workflows/check.yml" in text
    assert "uses: ./.github/workflows/install.yml" in text
    assert "git merge-base --is-ancestor" in text
    assert "runs-on: ubuntu-24.04-arm" in text
    assert "container: debian:trixie" in text
    assert "tools.build_release --tag" in text
    assert "--prerelease" in text
    assert "gh release create" in text and "--draft" in text
    assert "gh release delete" in text
    uses = [line.strip() for line in text.splitlines() if "uses:" in line]
    for line in uses:
        if line.startswith("uses: ./"):
            continue
        assert ACTION_USE.search(line), line


def test_the_checks_workflow_can_be_called_by_the_release_workflow() -> None:
    check = (ROOT / ".github" / "workflows" / "check.yml").read_text(encoding="utf-8")
    assert "workflow_call:" in check


def test_the_releasing_guide_names_the_commands_and_withdrawal() -> None:
    guide = (ROOT / "docs" / "releasing.md").read_text(encoding="utf-8")
    assert "git tag v1.0.0" in guide
    assert "git push origin v1.0.0" in guide
    assert "v1.0.0-rc1" in guide
    assert "higher" in guide
    assert "1.0.1" in guide
    assert "Pages" in guide


def test_the_changelog_has_notes_for_both_release_tags() -> None:
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert notes_for_tag(changelog, "v1.0.0")
    assert notes_for_tag(changelog, "v1.0.0-rc1")
