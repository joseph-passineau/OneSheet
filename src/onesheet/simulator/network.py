"""Let the simulator pretend the home network comes and goes."""

from __future__ import annotations

from collections.abc import Callable

from onesheet.web.address import AddressTracker


class SimulatedNetwork:
    """Switch the address seen by the service between present and absent."""

    def __init__(self, finder: Callable[[], str | None]) -> None:
        self._finder = finder
        self._online = True
        self._tracker = AddressTracker(finder=self._address)

    @property
    def tracker(self) -> AddressTracker:
        """Return the tracker the web service uses."""
        return self._tracker

    def _address(self) -> str | None:
        if not self._online:
            return None
        return self._finder()

    def set_online(self, online: bool) -> None:
        """Lose or regain the network, updating the tracker."""
        self._online = online
        self._tracker.refresh()
