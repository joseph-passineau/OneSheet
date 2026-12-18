"""Share the latest value with any number of async listeners."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from typing import Generic, TypeVar, cast

T = TypeVar("T")


class _Listener(Generic[T]):
    def __init__(self) -> None:
        self.event = asyncio.Event()
        self.value: T | None = None
        self.has_value = False


class Feed(Generic[T]):
    """Hold the latest value and wake listeners when it changes."""

    def __init__(self) -> None:
        self._latest: T | None = None
        self._has_latest = False
        self._closed = False
        self._listeners: set[_Listener[T]] = set()

    def publish(self, value: T) -> bool:
        """Publish a new value unless it equals the last one."""
        if self._closed:
            return False
        if self._has_latest and value == self._latest:
            return False
        self._latest = value
        self._has_latest = True
        for listener in self._listeners:
            listener.value = value
            listener.has_value = True
            listener.event.set()
        return True

    async def listen(self) -> AsyncGenerator[T, None]:
        """Yield the latest value at once, then each later one; slow readers skip ahead."""
        listener: _Listener[T] = _Listener()
        if not self._closed:
            self._listeners.add(listener)
        try:
            if self._has_latest:
                yield cast(T, self._latest)
            while True:
                if listener.has_value:
                    listener.has_value = False
                    yield cast(T, listener.value)
                    continue
                if self._closed:
                    return
                listener.event.clear()
                await listener.event.wait()
        finally:
            self._listeners.discard(listener)

    def close(self) -> None:
        """End every active iterator normally."""
        self._closed = True
        for listener in list(self._listeners):
            listener.event.set()
        self._listeners.clear()
