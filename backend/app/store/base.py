"""Storage interface for game rooms."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from ..models import GameState


class GameStore(ABC):
    @abstractmethod
    async def get(self, code: str) -> GameState | None: ...

    @abstractmethod
    async def save(self, state: GameState) -> None: ...

    @abstractmethod
    async def count(self) -> int: ...

    @abstractmethod
    async def codes(self) -> list[str]: ...

    @abstractmethod
    async def publish(self, code: str, version: int) -> None: ...

    @abstractmethod
    def subscribe(self, code: str) -> AsyncIterator[int]: ...

    @abstractmethod
    @asynccontextmanager
    async def lock(self, code: str) -> AsyncIterator[None]: ...
