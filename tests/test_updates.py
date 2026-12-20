"""Tests for the pure update rules: versions, release files and results."""

from __future__ import annotations

import pytest

from onesheet.updates import (
    MAX_ARCHIVE_BYTES,
    ReleaseError,
    ReleaseInfo,
    UpdateResult,
    UpdateStatus,
    is_newer,
    parse_release,
    result_sentence,
    version_numbers,
)
from onesheet.version import normalize_version, versions_match

SHA = "a" * 64
RELEASE = {
    "version": "1.1.0",
    "name": "onesheet-1.1.0-arm64.tar.gz",
    "size": 1234,
    "sha256": SHA,
}


def test_version_numbers_compare_as_numbers_not_text() -> None:
    assert is_newer("1.10.0", "1.9.0")
    assert is_newer("1.0.1", "1.0")
    assert is_newer("1.0.0", "0.9.9")
    assert not is_newer("1.9.0", "1.10.0")
    assert not is_newer("1.0.0", "1.0.0")
    assert not is_newer("1.0.0-rc1", "0.9.0")
    assert version_numbers("v1.2.3") == (1, 2, 3)
    assert version_numbers("1.0.0-rc1") is None
    assert version_numbers("made-up") is None


def test_trial_versions_are_compared_in_one_normalized_form() -> None:
    assert normalize_version("1.0.0-rc1") == "1.0.0rc1"
    assert normalize_version("1.0.0rc1") == "1.0.0rc1"
    assert normalize_version("1.0.0") == "1.0.0"
    assert versions_match("1.0.0-rc1", "1.0.0rc1")
    assert not versions_match("1.0.0-rc1", "1.0.0")
    assert is_newer("1.0.0", "1.0.0-rc1")
    assert is_newer("1.0.1", "1.0.0-rc1")
    assert not is_newer("1.1.0-rc1", "1.0.0")
    assert not is_newer("1.0.0-rc1", "1.0.0-rc1")


def test_release_information_is_checked() -> None:
    release = parse_release(RELEASE)
    assert release == ReleaseInfo("1.1.0", "onesheet-1.1.0-arm64.tar.gz", 1234, SHA)
    with pytest.raises(ReleaseError):
        parse_release({**RELEASE, "name": "../escape.tar.gz"})
    with pytest.raises(ReleaseError):
        parse_release({**RELEASE, "size": True})
    with pytest.raises(ReleaseError):
        parse_release({**RELEASE, "size": MAX_ARCHIVE_BYTES + 1})
    with pytest.raises(ReleaseError):
        parse_release({**RELEASE, "sha256": "short"})
    with pytest.raises(ReleaseError):
        parse_release([])


def test_results_carry_versions_and_are_worded_for_the_companion() -> None:
    cases = [
        (
            UpdateResult(UpdateStatus.NOTHING_NEWER, "1.0.0", "1.0.0"),
            "You have the latest version.",
        ),
        (UpdateResult(UpdateStatus.DONE, "1.0.0", "1.1.0"), "Updated to 1.1.0."),
        (
            UpdateResult(UpdateStatus.UNDONE, "1.0.0", "1.1.0"),
            "Version 1.1.0 didn't start, so 1.0.0 is back.",
        ),
        (
            UpdateResult(UpdateStatus.PLAYING, "1.0.0", "1.1.0"),
            "Something is playing. Try again after.",
        ),
        (
            UpdateResult(UpdateStatus.OFFLINE, "1.0.0", "1.1.0"),
            "The update server can't be reached. Try again.",
        ),
        (
            UpdateResult(UpdateStatus.CARD_FULL, "1.0.0", "1.1.0"),
            "Not enough space on the card to update.",
        ),
    ]
    for result, sentence in cases:
        assert result_sentence(result) == sentence
        assert UpdateResult.from_dict(result.to_dict()) == result
    assert "could not finish" in result_sentence(
        UpdateResult(UpdateStatus.FAILED, "1.0.0", "1.1.0")
    )
