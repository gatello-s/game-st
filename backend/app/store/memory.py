"""In-process store for local development and tests."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from ..models import GameState
from .base import GameStore


class MemoryStore(GameStore):
    def __init__(self) -> None:
        self._rooms: dict[str, GameState] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._subscribers: dict[str, set[asyncio.Queue[int]]] = {}

    async def get(self, code: str) -> GameState | None:
        return self._rooms.get(code)

    async def save(self, state: GameState) -> None:
        self._rooms[state.code] = state
        await self.publish(state.code, state.version)

    async def count(self) -> int:
        return len(self._rooms)

    async def codes(self) -> list[str]:
        return list(self._rooms)

    async def publish(self, code: str, version: int) -> None:
        for queue in list(self._subscribers.get(code, ())):
            queue.put_nowait(version)

    async def subscribe(self, code: str) -> AsyncIterator[int]:
        queue: asyncio.Queue[int] = asyncio.Queue(maxsize=64)
        self._subscribers.setdefault(code, set()).add(queue)
        try:
            while True:
                yield await queue.get()
        finally:
            self._subscribers.get(code, set()).discard(queue)

    @asynccontextmanager
    async def lock(self, code: str) -> AsyncIterator[None]:
        lock = self._locks.setdefault(code, asyncio.Lock())
        async with lock:
            yield
