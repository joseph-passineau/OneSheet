"""Keep the TMDB key in its own file, readable only by its owner."""

from __future__ import annotations

import logging
import os
import tempfile
from collections.abc import Mapping
from pathlib import Path

TOKEN_ENV = "ONESHEET_TMDB_TOKEN"
TOKEN_FILE_NAME = "tmdb-token"
OWNER_ONLY_MODE = 0o600
KEY_FROM_ENVIRONMENT_MESSAGE = "This key comes from the computer's environment."

_LOGGER = logging.getLogger(__name__)


class TokenFromEnvironmentError(RuntimeError):
    """Raised when saving a key while the environment variable is used."""


class TokenStore:
    """Read and save the TMDB key, with the environment variable winning."""

    def __init__(self, folder: Path, environment: Mapping[str, str]) -> None:
        self._folder = folder
        self._environment = environment

    @property
    def path(self) -> Path:
        """Return the token file's path."""
        return self._folder / TOKEN_FILE_NAME

    @property
    def from_environment(self) -> bool:
        """Return whether the environment variable provides the key."""
        return bool(self._environment.get(TOKEN_ENV))

    @property
    def token(self) -> str | None:
        """Return the key from the environment or its file, or None."""
        from_environment = self._environment.get(TOKEN_ENV)
        if from_environment:
            return from_environment
        try:
            content = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        except (OSError, UnicodeError):
            _LOGGER.warning("The saved TMDB key file could not be read.")
            return None
        value = content.strip()
        return value or None

    def save(self, token: str) -> None:
        """Write the key to another file, then rename it into place."""
        if self.from_environment:
            raise TokenFromEnvironmentError(KEY_FROM_ENVIRONMENT_MESSAGE)
        self._folder.mkdir(parents=True, exist_ok=True)
        handle, temporary_name = tempfile.mkstemp(prefix=".tmdb-token-", dir=self._folder)
        temporary = Path(temporary_name)
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as file:
                file.write(token)
            os.replace(temporary, self.path)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
