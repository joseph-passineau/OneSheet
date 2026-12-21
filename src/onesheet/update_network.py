"""Download, unpack and check the files of a OneSheet update."""

from __future__ import annotations

import hashlib
import logging
import os
import re
import shutil
import subprocess
import tarfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx

from onesheet.update_files import remove_work_folder
from onesheet.updates import (
    MAX_ARCHIVE_BYTES,
    ReleaseInfo,
    UpdateStatus,
    parse_release,
)
from onesheet.web.server import DEFAULT_PORT

DEFAULT_RELEASE_URL = (
    "https://github.com/joseph-passineau/OneSheet/releases/latest/download/release.json"
)
DEFAULT_HEALTH_URL = f"http://127.0.0.1:{DEFAULT_PORT}/api/health"
DEFAULT_RELEASES_API_URL = "https://api.github.com/repos/joseph-passineau/OneSheet/releases/latest"
GITHUB_HEADERS = {
    "Accept": "application/vnd.github+json",
    "User-Agent": "OneSheet",
}
DOWNLOAD_CHUNK_BYTES = 64 * 1024
HTTP_OK = 200
HEALTH_TIMEOUT_SECONDS = 120.0
STAY_UP_SECONDS = 30.0
POLL_SECONDS = 1.0
SETUP_TIMEOUT_SECONDS = 30 * 60
MIN_FREE_BYTES = 1024 * 1024 * 1024
HEADING_PREFIX_PATTERN = re.compile(r"(?m)^#+\s*")

_LOGGER = logging.getLogger("onesheet.updater")


class UpdateStopError(Exception):
    def __init__(self, status: UpdateStatus) -> None:
        super().__init__(status.value)
        self.status = status


def read_release(client: httpx.Client, release_url: str) -> ReleaseInfo:
    try:
        response = client.get(release_url)
    except httpx.HTTPError as error:
        _LOGGER.warning("Could not reach the update server: %s", error)
        raise UpdateStopError(UpdateStatus.OFFLINE) from None
    if response.status_code != HTTP_OK:
        _LOGGER.warning("Update server answered %s", response.status_code)
        raise UpdateStopError(UpdateStatus.OFFLINE)
    try:
        return parse_release(response.json())
    except ValueError as error:
        _LOGGER.warning("Bad release information: %s", error)
        raise UpdateStopError(UpdateStatus.FAILED) from None


def playing(client: httpx.Client, health_url: str) -> bool:
    try:
        response = client.get(health_url)
        if response.status_code != HTTP_OK:
            return False
        data = response.json()
        return isinstance(data, dict) and data.get("playing") is True
    except (httpx.HTTPError, ValueError):
        return False


def ensure_free_space(folder: Path) -> None:
    """Refuse an update when the card has less than 1 GB free."""
    if shutil.disk_usage(folder).free < MIN_FREE_BYTES:
        _LOGGER.warning("Not enough free space on the card for an update")
        raise UpdateStopError(UpdateStatus.CARD_FULL)


def download_archive(
    client: httpx.Client,
    release: ReleaseInfo,
    release_url: str,
    work_folder: Path,
) -> Path:
    remove_work_folder(work_folder)
    work_folder.mkdir(parents=True)
    path = work_folder / release.name
    url = release_url.rsplit("/", 1)[0] + "/" + release.name
    digest = hashlib.sha256()
    total = 0
    try:
        with client.stream("GET", url) as response:
            if response.status_code != HTTP_OK:
                raise UpdateStopError(UpdateStatus.OFFLINE)
            with path.open("wb") as file:
                for chunk in response.iter_bytes(DOWNLOAD_CHUNK_BYTES):
                    total += len(chunk)
                    if total > MAX_ARCHIVE_BYTES:
                        raise UpdateStopError(UpdateStatus.FAILED)
                    digest.update(chunk)
                    file.write(chunk)
    except httpx.HTTPError as error:
        _LOGGER.warning("The archive download failed: %s", error)
        raise UpdateStopError(UpdateStatus.OFFLINE) from None
    if total != release.size or digest.hexdigest() != release.sha256:
        _LOGGER.warning("The archive did not match release.json")
        raise UpdateStopError(UpdateStatus.FAILED)
    _LOGGER.info("Downloaded %s (%s bytes)", release.name, total)
    return path


def extract_archive(archive: Path, release: ReleaseInfo, work_folder: Path) -> Path:
    folder = work_folder / "archive"
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir()
    try:
        with tarfile.open(archive, "r:gz") as tar:
            for member in tar.getmembers():
                member_path = Path(member.name)
                if (
                    member_path.is_absolute()
                    or ".." in member_path.parts
                    or member.issym()
                    or member.islnk()
                ):
                    raise UpdateStopError(UpdateStatus.FAILED)
            tar.extractall(folder, filter="data")
    except (tarfile.TarError, EOFError) as error:
        _LOGGER.warning("The archive could not be opened: %s", error)
        raise UpdateStopError(UpdateStatus.FAILED) from None
    setup = folder / "setup.sh"
    version_file = folder / "VERSION"
    if not setup.is_file() or not version_file.is_file():
        raise UpdateStopError(UpdateStatus.FAILED)
    if version_file.read_text(encoding="utf-8").strip() != release.version:
        _LOGGER.warning("The archive VERSION does not match release.json")
        raise UpdateStopError(UpdateStatus.FAILED)
    return folder


def run_setup(bash: str, folder: Path, home: Path, version: str) -> None:
    environment = dict(os.environ)
    environment["HOME"] = home.as_posix()
    if os.path.dirname(bash):
        bash_folder = Path(bash).parent.as_posix()
        existing = environment.get("PATH", "")
        environment["PATH"] = f"{bash_folder}:/usr/bin:/bin:{existing}"
    try:
        completed = subprocess.run(
            [bash, str(folder / "setup.sh"), "--update"],
            cwd=folder,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=SETUP_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        _LOGGER.warning("setup.sh took more than 30 minutes and was stopped")
        raise UpdateStopError(UpdateStatus.FAILED) from None
    if completed.stdout:
        _LOGGER.debug("setup.sh output: %s", completed.stdout.strip())
    if completed.returncode != 0:
        _LOGGER.warning("setup.sh failed: %s", completed.stderr.strip())
        raise UpdateStopError(UpdateStatus.FAILED)
    version_folder = home / ".local" / "share" / "onesheet" / "versions" / version
    if not (version_folder / "complete").is_file():
        _LOGGER.warning("setup.sh did not finish version %s", version)
        raise UpdateStopError(UpdateStatus.FAILED)


def health_ready(client: httpx.Client, health_url: str, version: str) -> bool:
    try:
        response = client.get(health_url)
        if response.status_code != HTTP_OK:
            return False
        data = response.json()
        return (
            isinstance(data, dict) and data.get("version") == version and data.get("ready") is True
        )
    except (httpx.HTTPError, ValueError):
        return False


@dataclass(frozen=True)
class HealthChecks:
    """Poll the service health route for the new version and then the old one."""

    client: httpx.Client
    health_url: str
    clock: Callable[[], float]
    sleep: Callable[[float], None]
    poll_interval: float

    def wait(self, version: str, timeout: float) -> bool:
        """Wait until the version answers ready, or the timeout passes."""
        deadline = self.clock() + timeout
        while True:
            if health_ready(self.client, self.health_url, version):
                return True
            now = self.clock()
            if now >= deadline:
                return False
            self.sleep(min(self.poll_interval, max(0.0, deadline - now)))

    def stays_up(self, version: str, seconds: float) -> bool:
        """Check the version answers ready throughout the proof time."""
        deadline = self.clock() + seconds
        while self.clock() < deadline:
            if not health_ready(self.client, self.health_url, version):
                return False
            remaining = deadline - self.clock()
            if remaining <= 0:
                break
            self.sleep(min(self.poll_interval, remaining))
        return health_ready(self.client, self.health_url, version)


def read_release_notes(client: httpx.Client, releases_api_url: str) -> str:
    """Read the release notes from GitHub; they are plain text."""
    try:
        response = client.get(releases_api_url, headers=GITHUB_HEADERS)
    except httpx.HTTPError as error:
        _LOGGER.warning("Could not read release notes from GitHub: %s", error)
        return ""
    if response.status_code != HTTP_OK:
        _LOGGER.warning("GitHub release notes answered %s", response.status_code)
        return ""
    try:
        data = response.json()
    except ValueError as error:
        _LOGGER.warning("GitHub release notes were not JSON: %s", error)
        return ""
    if not isinstance(data, dict):
        return ""
    body = data.get("body")
    return HEADING_PREFIX_PATTERN.sub("", body) if isinstance(body, str) else ""
