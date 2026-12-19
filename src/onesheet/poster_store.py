"""Keep the display's poster files on the device."""

from __future__ import annotations

import contextlib
import logging
import os
import re
import tempfile
import time
from collections.abc import Iterable
from pathlib import Path

import httpx

from onesheet.background import run_in_daemon
from onesheet.tmdb import poster_url
from onesheet.tmdb_parsing import CatalogError

MAX_AGE_SECONDS = 150 * 24 * 60 * 60
MAX_POSTER_BYTES = 20 * 1024 * 1024
HTTP_OK = 200
POSTER_SIZE = "original"
CHUNK_BYTES = 64 * 1024
FILENAME_PATTERN = re.compile(r"^[A-Za-z0-9_-]+\.(?:jpg|png)$")

_LOGGER = logging.getLogger(__name__)


def poster_filename(path: str) -> str | None:
    """Return the file name for a TMDB poster path, or None when refused."""
    if not isinstance(path, str) or not path.startswith("/"):
        return None
    name = path[1:]
    if not FILENAME_PATTERN.fullmatch(name):
        return None
    return name


def _scan_folder(folder: Path) -> dict[str, float]:
    if not folder.is_dir():
        return {}
    found: dict[str, float] = {}
    for entry in folder.iterdir():
        if not entry.is_file() or not FILENAME_PATTERN.fullmatch(entry.name):
            continue
        try:
            found[entry.name] = entry.stat().st_mtime
        except OSError:
            continue
    return found


class PosterStore:
    """Keep poster files in one folder, with their ages in memory."""

    def __init__(self, folder: Path) -> None:
        self._folder = Path(folder)
        self._mtimes = _scan_folder(self._folder)

    @property
    def folder(self) -> Path:
        """Return the folder holding the posters."""
        return self._folder

    def has(self, path: str) -> bool:
        """Return whether a fresh copy of this poster is in memory."""
        name = poster_filename(path)
        if name is None:
            return False
        mtime = self._mtimes.get(name)
        if mtime is None:
            return False
        return time.time() - mtime < MAX_AGE_SECONDS

    async def file(self, path: str) -> bytes | None:
        """Read a stored poster, or return None when it is not there."""
        name = poster_filename(path)
        if name is None:
            return None

        def read() -> bytes | None:
            try:
                return (self._folder / name).read_bytes()
            except OSError:
                return None

        content = await run_in_daemon(read)
        if content is None:
            self._mtimes.pop(name, None)
        return content

    async def save(self, path: str, content: bytes) -> None:
        """Write a poster atomically, so a power cut never leaves half an image."""
        name = poster_filename(path)
        if name is None:
            raise ValueError(f"Refused poster path: {path!r}")

        def write() -> float:
            self._folder.mkdir(parents=True, exist_ok=True)
            descriptor, temporary = tempfile.mkstemp(
                dir=self._folder, prefix=f".{name}.", suffix=".tmp"
            )
            try:
                with os.fdopen(descriptor, "wb") as stream:
                    stream.write(content)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, self._folder / name)
                return (self._folder / name).stat().st_mtime
            except BaseException:
                with contextlib.suppress(OSError):
                    os.unlink(temporary)
                raise

        mtime = await run_in_daemon(write)
        self._mtimes[name] = mtime

    async def keep_only(self, paths: Iterable[str]) -> None:
        """Delete other posters, old posters and unfinished files."""
        wanted = {name for path in paths if (name := poster_filename(path)) is not None}

        def clean() -> dict[str, float]:
            if not self._folder.is_dir():
                return {}
            now = time.time()
            kept: dict[str, float] = {}
            for entry in self._folder.iterdir():
                if not entry.is_file():
                    continue
                try:
                    mtime = entry.stat().st_mtime
                except OSError:
                    continue
                fresh = now - mtime < MAX_AGE_SECONDS
                if entry.name in wanted and FILENAME_PATTERN.fullmatch(entry.name) and fresh:
                    kept[entry.name] = mtime
                    continue
                with contextlib.suppress(FileNotFoundError):
                    entry.unlink()
            return kept

        self._mtimes = await run_in_daemon(clean)


def _image_content(response: httpx.Response) -> bytes:
    if response.status_code != HTTP_OK:
        raise CatalogError(f"Image server returned status {response.status_code}")
    content_type = response.headers.get("content-type", "")
    if not content_type.lower().startswith("image/"):
        raise CatalogError("Image server did not return an image")
    chunks: list[bytes] = []
    total = 0
    for chunk in response.iter_bytes(CHUNK_BYTES):
        total += len(chunk)
        if total > MAX_POSTER_BYTES:
            raise CatalogError("The poster image is too large")
        chunks.append(chunk)
    if total == 0:
        raise CatalogError("The poster image is empty")
    return b"".join(chunks)


def download_poster(client: httpx.Client, path: str) -> bytes:
    """Fetch the original poster image from TMDB's image server."""
    if poster_filename(path) is None:
        raise CatalogError("Refused poster path")
    try:
        with client.stream("GET", poster_url(path, POSTER_SIZE)) as response:
            return _image_content(response)
    except CatalogError:
        raise
    except httpx.HTTPError:
        raise CatalogError("Could not reach the image server") from None
