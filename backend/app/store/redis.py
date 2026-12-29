"""Redis-backed store with Pub/Sub for multi-worker public deployments."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import redis.asyncio as aioredis

from ..models import GameState
from .base import GameStore


def _key(code: str) -> str:
    return f"gst:room:{code}"


def _channel(code: str) -> str:
    return f"gst:changes:{code}"


def _lock_key(code: str) -> str:
    return f"gst:lock:{code}"


class RedisStore(GameStore):
    def __init__(self, redis_url: str) -> None:
        self._redis = aioredis.from_url(redis_url, decode_responses=True)

    async def get(self, code: str) -> GameState | None:
        raw = await self._redis.get(_key(code))
        if raw is None:
            return None
        return GameState.model_validate_json(raw)

    async def save(self, state: GameState) -> None:
        ttl = 60 * 60 * 24 * 7  # keep rooms for a week
        await self._redis.set(_key(state.code), state.model_dump_json(), ex=ttl)
        await self.publish(state.code, state.version)

    async def count(self) -> int:
        return len(await self.codes())

    async def codes(self) -> list[str]:
        prefix = "gst:room:"
        return [key[len(prefix) :] async for key in self._redis.scan_iter(match=f"{prefix}*")]

    async def publish(self, code: str, version: int) -> None:
        await self._redis.publish(_channel(code), str(version))

    async def subscribe(self, code: str) -> AsyncIterator[int]:
        pubsub = self._redis.pubsub()
        await pubsub.subscribe(_channel(code))
        try:
            async for message in pubsub.listen():
                if message.get("type") == "message":
                    try:
                        yield int(message["data"])
                    except (ValueError, TypeError):
                        continue
        finally:
            await pubsub.unsubscribe(_channel(code))
            await pubsub.aclose()

    @asynccontextmanager
    async def lock(self, code: str) -> AsyncIterator[None]:
        async with self._redis.lock(_lock_key(code), timeout=30, blocking_timeout=30):
            yield

    async def close(self) -> None:
        await self._redis.aclose()
