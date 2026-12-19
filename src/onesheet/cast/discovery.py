"""Find players on the local network and record each one."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID

from pychromecast import Chromecast, get_chromecast_from_cast_info
from pychromecast.discovery import AbstractCastListener, CastBrowser
from pychromecast.error import PyChromecastError, RequestTimeout
from pychromecast.models import CastInfo
from zeroconf import Zeroconf

from onesheet.cast.entries import Entry, Kind
from onesheet.cast.listener import listen_to_player, record_safely

UPDATE_INTERVAL_SECONDS = 30.0
CONNECT_TIMEOUT_SECONDS = 10.0
DISCONNECT_TIMEOUT_SECONDS = 5.0

_LOGGER = logging.getLogger(__name__)


class _DiscoveryListener(AbstractCastListener):
    def __init__(self, on_add: Callable[[UUID], None]) -> None:
        self._on_add = on_add

    def add_cast(self, uuid: UUID, service: str) -> None:
        self._on_add(uuid)

    def remove_cast(self, uuid: UUID, service: str, cast_info: CastInfo) -> None:
        pass

    def update_cast(self, uuid: UUID, service: str) -> None:
        pass


class PlayerRecorder:
    """Discover players and record each one until stopped."""

    def __init__(
        self,
        record: Callable[[Entry], None],
        addresses: list[str] | None = None,
    ) -> None:
        self._record = record
        self._addresses = addresses
        self._lock = threading.Lock()
        self._seen: set[UUID] = set()
        self._players: dict[str, Chromecast] = {}
        self._stopping = False
        self._stop_updates = threading.Event()
        self._zeroconf: Zeroconf | None = None
        self._browser: CastBrowser | None = None
        self._update_thread: threading.Thread | None = None

    def __enter__(self) -> PlayerRecorder:
        self._zeroconf = Zeroconf()
        try:
            listener = _DiscoveryListener(self._player_discovered)
            self._browser = CastBrowser(
                listener,
                self._zeroconf,
                known_hosts=self._addresses,
            )
            self._browser.start_discovery()
            self._update_thread = threading.Thread(
                target=self._update_loop,
                name="onesheet-probe-updates",
                daemon=True,
            )
            self._update_thread.start()
        except BaseException:
            self._close_after_failed_enter()
            raise
        return self

    def _close_after_failed_enter(self) -> None:
        try:
            if self._browser is not None:
                self._browser.stop_discovery()
        except Exception:
            _LOGGER.exception("Could not stop discovery after a failed start")
        finally:
            if self._zeroconf is not None:
                self._zeroconf.close()

    def __exit__(self, *_exc_info: object) -> None:
        self._stop_updates.set()
        with self._lock:
            self._stopping = True
            players = list(self._players.values())
        if self._update_thread is not None:
            self._update_thread.join()
        try:
            if self._browser is not None:
                self._browser.stop_discovery()
        finally:
            try:
                for player in players:
                    self._disconnect(player)
            finally:
                if self._zeroconf is not None:
                    self._zeroconf.close()

    def _player_discovered(self, uuid: UUID) -> None:
        with self._lock:
            if self._stopping or uuid in self._seen or self._browser is None:
                return
            cast_info = self._browser.devices.get(uuid)
            if cast_info is None:
                return
            self._seen.add(uuid)
        thread = threading.Thread(
            target=self._connect,
            args=(uuid, cast_info),
            name=f"onesheet-probe-connect-{uuid}",
            daemon=True,
        )
        thread.start()

    def _connect(self, uuid: UUID, cast_info: CastInfo) -> None:
        player_id = str(uuid)
        try:
            player = get_chromecast_from_cast_info(cast_info, self._zeroconf)
        except (PyChromecastError, OSError) as error:
            self._record_error(player_id, error)
            return
        if not self._start_listening(player_id, player):
            return
        try:
            player.wait(timeout=CONNECT_TIMEOUT_SECONDS)
        except RequestTimeout as error:
            if not self._is_stopping():
                self._record_error(player_id, error)
        except (PyChromecastError, OSError, TimeoutError) as error:
            self._fail_player(player_id, player, error)

    def _start_listening(self, player_id: str, player: Chromecast) -> bool:
        if self._is_stopping():
            return False
        try:
            listen_to_player(player, self._record)
        except (PyChromecastError, OSError, TimeoutError) as error:
            if not self._is_stopping():
                self._record_error(player_id, error)
            return False
        return self._start_player(player_id, player)

    def _start_player(self, player_id: str, player: Chromecast) -> bool:
        failure: BaseException | None = None
        stopping = False
        with self._lock:
            if self._stopping:
                return False
            self._players[player_id] = player
            try:
                player.start()
            except (PyChromecastError, OSError, TimeoutError) as error:
                failure = error
                stopping = self._stopping
                self._players.pop(player_id, None)
            else:
                return True
        if failure is not None and not stopping:
            self._record_error(player_id, failure)
        return False

    def _fail_player(self, player_id: str, player: Chromecast, error: BaseException) -> None:
        with self._lock:
            stopping = self._stopping
            self._players.pop(player_id, None)
        if not stopping:
            self._record_error(player_id, error)
        self._disconnect(player)

    def _is_stopping(self) -> bool:
        with self._lock:
            return self._stopping

    def _record_error(self, player_id: str, error: BaseException) -> None:
        entry = Entry(
            time=datetime.now(UTC),
            kind=Kind.ERROR,
            player=player_id,
            data={"text": str(error)},
        )
        record_safely(self._record, entry)

    def _disconnect(self, player: Chromecast) -> None:
        try:
            player.disconnect(timeout=DISCONNECT_TIMEOUT_SECONDS)
        except (PyChromecastError, OSError) as error:
            _LOGGER.warning("Could not disconnect player cleanly: %s", error)

    def _update_loop(self) -> None:
        while not self._stop_updates.wait(UPDATE_INTERVAL_SECONDS):
            self._request_media_statuses()

    def _request_media_statuses(self) -> None:
        with self._lock:
            players = list(self._players.values())
        for player in players:
            controller = player.media_controller
            if not controller.is_active:
                continue
            try:
                controller.update_status()
            except (PyChromecastError, OSError) as error:
                _LOGGER.warning("Could not request media status: %s", error)
