"""Remember the players seen since the start and decide which ones to follow."""

from __future__ import annotations

from dataclasses import dataclass, replace

from onesheet.cast.entries import Entry, Kind

UNFOLLOWED_CAST_TYPES = frozenset({"audio", "group"})
CONNECTED_STATUSES = frozenset({"CONNECTED", "CONNECTING"})
UNKNOWN_PLAYER_NAME = "A player"


@dataclass(frozen=True)
class Player:
    """One player seen since the start."""

    id: str
    name: str | None = None
    cast_type: str | None = None
    connected: bool = True


def _text(value: object) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def follows_player(
    identifier: str, followed: tuple[str, ...] | None, cast_type: str | None
) -> bool:
    """Return whether a player is followed under the current choice."""
    if followed is None:
        return cast_type not in UNFOLLOWED_CAST_TYPES
    return identifier in followed


class PlayerList:
    """Keep every player seen since the start of the service."""

    def __init__(self) -> None:
        self._players: dict[str, Player] = {}

    def handle(self, entry: Entry) -> None:
        """Learn a player's details or connection state from an entry."""
        if entry.player is None:
            return
        player = self._players.get(entry.player)
        if player is None:
            player = Player(id=entry.player)
        if entry.kind is Kind.PLAYER:
            player = replace(
                player,
                name=_text(entry.data.get("name")) or player.name,
                cast_type=_text(entry.data.get("cast_type")) or player.cast_type,
            )
        elif entry.kind is Kind.CONNECTION:
            status = entry.data.get("status")
            if isinstance(status, str):
                player = replace(player, connected=status in CONNECTED_STATUSES)
        self._players[entry.player] = player

    def get(self, identifier: str) -> Player | None:
        """Return a known player, or None."""
        return self._players.get(identifier)

    def all(self) -> list[Player]:
        """Return every player seen since the start."""
        return list(self._players.values())

    def name_of(self, identifier: str) -> str | None:
        player = self._players.get(identifier)
        return player.name if player is not None else None
