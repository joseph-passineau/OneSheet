"""Rules for OneSheet updates: versions, release files and results."""

from __future__ import annotations

import errno
import re
import sqlite3
from dataclasses import dataclass
from enum import StrEnum

from onesheet.version import version_parts

MAX_ARCHIVE_BYTES = 200 * 1024 * 1024
ARCHIVE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*\.tar\.gz$")
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


class ReleaseError(ValueError):
    """The release information or archive cannot be trusted."""


class UpdateStatus(StrEnum):
    """What an update attempt ended with."""

    NOTHING_NEWER = "nothing-newer"
    DONE = "done"
    UNDONE = "undone"
    PLAYING = "playing"
    OFFLINE = "offline"
    CARD_FULL = "card-full"
    FAILED = "failed"


@dataclass(frozen=True)
class ReleaseInfo:
    """The release.json of one OneSheet release."""

    version: str
    name: str
    size: int
    sha256: str


@dataclass(frozen=True)
class UpdateResult:
    """The one result of an update kept for the companion."""

    status: UpdateStatus
    current_version: str
    next_version: str | None = None

    def to_dict(self) -> dict[str, str | None]:
        return {
            "status": self.status.value,
            "current_version": self.current_version,
            "next_version": self.next_version,
        }

    @classmethod
    def from_dict(cls, data: object) -> UpdateResult:
        if not isinstance(data, dict):
            raise ValueError("The update result is not an object.")
        status = data.get("status")
        current = data.get("current_version")
        next_version = data.get("next_version")
        if not isinstance(status, str) or not isinstance(current, str):
            raise ValueError("The update result has no status or version.")
        if next_version is not None and not isinstance(next_version, str):
            raise ValueError("The update result has a bad new version.")
        return cls(UpdateStatus(status), current, next_version)


def version_numbers(version: str) -> tuple[int, ...] | None:
    """Return the numeric parts of a stable release version, or None otherwise."""
    parsed = version_parts(version)
    if parsed is None or parsed[1]:
        return None
    return parsed[0]


def is_newer(candidate: str, current: str) -> bool:
    """Say whether candidate is a stable version higher than current."""
    newer = version_parts(candidate)
    older = version_parts(current)
    if newer is None or older is None or newer[1]:
        return False
    newer_release, _ = newer
    older_release, older_trial = older
    length = max(len(newer_release), len(older_release))
    padded_newer = newer_release + (0,) * (length - len(newer_release))
    padded_older = older_release + (0,) * (length - len(older_release))
    if padded_newer != padded_older:
        return padded_newer > padded_older
    return older_trial


def parse_release(data: object) -> ReleaseInfo:
    """Read and check the fields of a release.json object."""
    if not isinstance(data, dict):
        raise ReleaseError("The release information is not an object.")
    version = data.get("version")
    name = data.get("name")
    size = data.get("size")
    sha256 = data.get("sha256")
    if not isinstance(version, str) or not version.strip():
        raise ReleaseError("The release information has no version.")
    if not isinstance(name, str) or not ARCHIVE_NAME_PATTERN.match(name):
        raise ReleaseError("The release archive name is not safe.")
    if not isinstance(size, int) or isinstance(size, bool) or size < 0:
        raise ReleaseError("The release archive size is not valid.")
    if size > MAX_ARCHIVE_BYTES:
        raise ReleaseError("The release archive is larger than 200 MB.")
    if not isinstance(sha256, str) or not SHA256_PATTERN.match(sha256.lower()):
        raise ReleaseError("The release archive fingerprint is not valid.")
    return ReleaseInfo(
        version=version.strip(),
        name=name,
        size=size,
        sha256=sha256.lower(),
    )


FAILED_SENTENCE = "The update could not finish. Try again."
STATIC_SENTENCES = {
    UpdateStatus.NOTHING_NEWER: "You have the latest version.",
    UpdateStatus.PLAYING: "Something is playing. Try again after.",
    UpdateStatus.OFFLINE: "The update server can't be reached. Try again.",
    UpdateStatus.CARD_FULL: "Not enough space on the card to update.",
    UpdateStatus.FAILED: FAILED_SENTENCE,
}


def result_sentence(result: UpdateResult) -> str:
    """Word an update result for the companion and the command line."""
    if result.status is UpdateStatus.DONE:
        return f"Updated to {result.next_version}."
    if result.status is UpdateStatus.UNDONE:
        return f"Version {result.next_version} didn't start, so {result.current_version} is back."
    return STATIC_SENTENCES.get(result.status, FAILED_SENTENCE)


def error_status(error: OSError | sqlite3.Error) -> UpdateStatus:
    """Map a file or database error to the update result it deserves."""
    if isinstance(error, sqlite3.Error):
        code = getattr(error, "sqlite_errorcode", 0)
        return (
            UpdateStatus.CARD_FULL if (code & 0xFF) == sqlite3.SQLITE_FULL else UpdateStatus.FAILED
        )
    return UpdateStatus.CARD_FULL if error.errno == errno.ENOSPC else UpdateStatus.FAILED
