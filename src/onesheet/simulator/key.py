"""Made-up TMDB keys and in-memory key storage for the simulator."""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

from onesheet.tmdb import BAD_KEY_MESSAGE
from onesheet.token_store import (
    KEY_FROM_ENVIRONMENT_MESSAGE,
    TOKEN_ENV,
    TokenFromEnvironmentError,
    TokenStore,
)

MADE_UP_KEY_PATTERN = re.compile(r"^made-up[-_ ]*[A-Za-z0-9]+(?:[-_ ][A-Za-z0-9]+)*$")


def check_simulator_key(token: str) -> str | None:
    """Accept a made-up key without asking TMDB."""
    if MADE_UP_KEY_PATTERN.fullmatch(token.strip()):
        return None
    return BAD_KEY_MESSAGE


class SimulatorTokenStore(TokenStore):
    """Keep the key in memory and never read or write the token file."""

    def __init__(self, environment: Mapping[str, str] | None = None) -> None:
        super().__init__(Path(), {} if environment is None else environment)
        self._memory_token: str | None = None

    @property
    def token(self) -> str | None:
        """Return the environment key or the key saved in this run."""
        from_environment = self._environment.get(TOKEN_ENV)
        if from_environment:
            return from_environment
        return self._memory_token

    def save(self, token: str) -> None:
        """Keep the key in memory without touching the token file."""
        if self.from_environment:
            raise TokenFromEnvironmentError(KEY_FROM_ENVIRONMENT_MESSAGE)
        self._memory_token = token
