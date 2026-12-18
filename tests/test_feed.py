"""Tests for the live value feed."""

from __future__ import annotations

import asyncio

import pytest

from onesheet.feed import Feed


def test_publish_of_equal_value_does_nothing() -> None:
    async def scenario() -> None:
        feed: Feed[str] = Feed()
        feed.publish("one")
        stream = feed.listen()
        assert await anext(stream) == "one"
        waiting = asyncio.create_task(anext(stream))
        await asyncio.sleep(0)
        feed.publish("one")
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert not waiting.done()
        feed.publish("two")
        assert await asyncio.wait_for(waiting, 1) == "two"
        await stream.aclose()

    asyncio.run(scenario())


def test_latest_value_is_given_at_once_then_each_new_one() -> None:
    async def scenario() -> None:
        feed: Feed[str] = Feed()
        feed.publish("first")
        stream = feed.listen()
        assert await anext(stream) == "first"
        feed.publish("second")
        assert await anext(stream) == "second"
        await stream.aclose()

    asyncio.run(scenario())


def test_slow_listener_skips_to_the_latest_value() -> None:
    async def scenario() -> None:
        feed: Feed[str] = Feed()
        feed.publish("first")
        stream = feed.listen()
        assert await anext(stream) == "first"
        feed.publish("second")
        feed.publish("third")
        feed.publish("fourth")
        assert await anext(stream) == "fourth"
        await stream.aclose()

    asyncio.run(scenario())


def test_several_listeners_each_get_the_value() -> None:
    async def scenario() -> None:
        feed: Feed[str] = Feed()
        feed.publish("a")
        first = feed.listen()
        second = feed.listen()
        assert await anext(first) == "a"
        assert await anext(second) == "a"
        feed.publish("b")
        assert await anext(first) == "b"
        assert await anext(second) == "b"
        await first.aclose()
        await second.aclose()

    asyncio.run(scenario())


def test_close_ends_every_iterator_normally() -> None:
    async def scenario() -> None:
        feed: Feed[str] = Feed()
        feed.publish("start")
        first = feed.listen()
        second = feed.listen()
        assert await anext(first) == "start"
        assert await anext(second) == "start"
        feed.close()
        with pytest.raises(StopAsyncIteration):
            await anext(first)
        with pytest.raises(StopAsyncIteration):
            await anext(second)

    asyncio.run(scenario())
