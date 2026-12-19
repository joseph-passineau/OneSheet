"""Find the computer's address on the home network."""

from __future__ import annotations

import asyncio
import io
import socket
from collections.abc import Awaitable, Callable

import segno

PROBE_ADDRESS = "192.0.2.1"
PROBE_PORT = 80
ADDRESS_REFRESH_SECONDS = 60.0
NO_ADDRESS_RETRY_SECONDS = 5.0
NO_ADDRESS_VALUES = ("", "0.0.0.0", "127.0.0.1", "::1")
QR_BORDER = 0
QR_SCALE = 10
QR_DARK = "#000"
QR_LIGHT = "#fff"
Sleeper = Callable[[float], Awaitable[None]]


def qr_url(address: str) -> str:
    """Build the text encoded in the QR code, in capitals."""
    return f"HTTP://{address.upper()}/"


def qr_svg(address: str) -> str:
    """Make the smallest standard QR code for the companion address."""
    qr = segno.make(qr_url(address), error="l", boost_error=False, micro=False)
    buffer = io.BytesIO()
    qr.save(
        buffer,
        kind="svg",
        border=QR_BORDER,
        scale=QR_SCALE,
        dark=QR_DARK,
        light=QR_LIGHT,
    )
    return buffer.getvalue().decode("utf-8")


def find_network_address() -> str | None:
    """Ask the routing table for the home network address, sending nothing."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect((PROBE_ADDRESS, PROBE_PORT))
        address = sock.getsockname()[0]
    except OSError:
        return None
    finally:
        sock.close()
    if not isinstance(address, str) or address in NO_ADDRESS_VALUES:
        return None
    return address


class AddressTracker:
    """Keep the current home network address, checked again every minute."""

    def __init__(
        self,
        finder: Callable[[], str | None] = find_network_address,
        interval_seconds: float = ADDRESS_REFRESH_SECONDS,
        sleep: Sleeper = asyncio.sleep,
    ) -> None:
        self._finder = finder
        self._interval_seconds = interval_seconds
        self._sleep = sleep
        self._address: str | None = None
        self._listeners: list[Callable[[], None]] = []

    @property
    def address(self) -> str | None:
        return self._address

    def add_listener(self, listener: Callable[[], None]) -> None:
        """Call listener whenever the address changes."""
        self._listeners.append(listener)

    def remove_listener(self, listener: Callable[[], None]) -> None:
        """Stop calling a listener on address changes."""
        if listener in self._listeners:
            self._listeners.remove(listener)

    def refresh(self) -> str | None:
        """Check the address once right now."""
        address = self._finder()
        if address != self._address:
            self._address = address
            for listener in list(self._listeners):
                listener()
        return self._address

    async def run(self) -> None:
        """Check the address again after every interval."""
        while True:
            interval = (
                self._interval_seconds if self._address is not None else NO_ADDRESS_RETRY_SECONDS
            )
            await self._sleep(interval)
            self.refresh()
