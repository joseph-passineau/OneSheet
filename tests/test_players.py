"""Tests for remembering players and following only the chosen ones."""

from __future__ import annotations

from datetime import timedelta

from engine_helpers import (
    LIGHTHOUSE,
    PLAYER,
    PLAYER_TWO,
    T0,
    film_media,
    make_entry,
    matched,
    player_entry,
    receiver_entry,
)

from onesheet.cast.entries import Entry, Kind
from onesheet.cast.messages import MEDIA_NAMESPACE
from onesheet.engine import Engine
from onesheet.now_playing import MatchedPlayback
from onesheet.players import PlayerList, follows_player
from onesheet.settings import PlayersSettings, Settings

SPEAKER = "00000000-0000-0000-0000-000000000003"
GROUP = "00000000-0000-0000-0000-000000000004"


def _player_entry(cast_type: str, name: str, player: str) -> Entry:
    return Entry(
        time=T0,
        kind=Kind.PLAYER,
        player=player,
        data={"name": name, "cast_type": cast_type},
    )


def _media_entry(player: str) -> Entry:
    item = {
        "playerState": "PLAYING",
        "mediaSessionId": 1,
        "currentTime": 0.0,
        "media": film_media(),
    }
    return make_entry(
        T0,
        Kind.MESSAGE,
        {
            "namespace": MEDIA_NAMESPACE,
            "payload": {"type": "MEDIA_STATUS", "status": [item]},
        },
        player,
    )


def _film_at(engine: Engine, player: str, cast_type: str, name: str) -> None:
    engine.handle(_player_entry(cast_type, name, player))
    engine.handle(receiver_entry(T0, player=player))
    engine.handle(_media_entry(player))


def _follow(engine: Engine, followed: tuple[str, ...] | None) -> None:
    engine.set_idle([], Settings(players=PlayersSettings(followed=followed)))


def test_player_list_learns_name_cast_type_and_connection_since_the_start() -> None:
    players = PlayerList()
    players.handle(_player_entry("cast", " Living room TV ", PLAYER))
    assert players.name_of(PLAYER) == "Living room TV"
    known = players.get(PLAYER)
    assert known is not None
    assert (known.name, known.cast_type, known.connected) == ("Living room TV", "cast", True)

    players.handle(
        Entry(time=T0, kind=Kind.CONNECTION, player=PLAYER, data={"status": "DISCONNECTED"})
    )
    disconnected = players.get(PLAYER)
    assert disconnected is not None
    assert disconnected.connected is False
    players.handle(
        Entry(time=T0, kind=Kind.CONNECTION, player=PLAYER, data={"status": "CONNECTED"})
    )
    connected = players.get(PLAYER)
    assert connected is not None
    assert connected.connected is True
    assert players.get(PLAYER_TWO) is None


def test_default_follows_cast_but_not_speaker_or_group_until_a_choice_is_made() -> None:
    assert follows_player(PLAYER, None, "cast") is True
    assert follows_player(SPEAKER, None, "audio") is False
    assert follows_player(GROUP, None, "group") is False
    assert follows_player(SPEAKER, (SPEAKER,), "audio") is True
    assert follows_player(PLAYER, (SPEAKER,), "cast") is False
    assert follows_player(SPEAKER, (), "audio") is False


def test_a_speaker_and_a_group_are_ignored_before_the_choice_and_followed_after() -> None:
    engine = Engine()
    _film_at(engine, SPEAKER, "audio", "Kitchen speaker")
    _film_at(engine, GROUP, "group", "Whole house")
    assert engine.match_requests(T0) == []
    assert engine.state(T0).choice is None

    _follow(engine, (SPEAKER,))
    requests = engine.match_requests(T0)
    assert len(requests) == 1
    engine.match_finished(requests[0], matched(LIGHTHOUSE), T0)
    choice = engine.state(T0 + timedelta(seconds=1)).choice
    assert isinstance(choice, MatchedPlayback)
    assert choice.playback.player == SPEAKER
    assert choice.title == LIGHTHOUSE


def test_a_new_player_is_not_followed_once_the_owner_has_chosen() -> None:
    engine = Engine()
    _follow(engine, (SPEAKER,))
    _film_at(engine, PLAYER, "cast", "Living room TV")
    assert engine.match_requests(T0) == []
    assert engine.state(T0).choice is None
    known = engine.players.get(PLAYER)
    assert known is not None
    assert known.name == "Living room TV"


def test_a_player_ignored_during_its_film_shows_its_title_when_followed_again() -> None:
    engine = Engine()
    _follow(engine, ())
    engine.handle(player_entry(T0, "Living room TV"))
    engine.handle(receiver_entry(T0))
    engine.handle(_media_entry(PLAYER))
    assert engine.match_requests(T0) == []
    assert engine.state(T0).choice is None

    _follow(engine, (PLAYER,))
    requests = engine.match_requests(T0)
    assert len(requests) == 1
    engine.match_finished(requests[0], matched(LIGHTHOUSE), T0)
    choice = engine.state(T0 + timedelta(seconds=1)).choice
    assert isinstance(choice, MatchedPlayback)
    assert choice.title == LIGHTHOUSE
