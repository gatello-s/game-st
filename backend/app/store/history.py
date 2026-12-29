"""Optional durable match history in Postgres."""

from __future__ import annotations

import json

import asyncpg

from ..models import GameState


class HistoryRepo:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._pool: asyncpg.Pool | None = None

    async def connect(self) -> None:
        self._pool = await asyncpg.create_pool(self._dsn, min_size=1, max_size=5)
        async with self._pool.acquire() as conn:
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS matches (
                    room_code   TEXT NOT NULL,
                    round_number INT NOT NULL,
                    winner      TEXT NOT NULL,
                    reason      TEXT NOT NULL DEFAULT '',
                    score_red   INT NOT NULL,
                    score_blue  INT NOT NULL,
                    finished_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                    PRIMARY KEY (room_code, round_number)
                )
                """
            )

    async def record_round(self, state: GameState, reason: str = "") -> None:
        if self._pool is None or state.round_winner is None:
            return
        async with self._pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO matches (room_code, round_number, winner, reason, score_red, score_blue)
                VALUES ($1, $2, $3, $4, $5, $6)
                ON CONFLICT (room_code, round_number) DO NOTHING
                """,
                state.code,
                state.round_number,
                state.round_winner,
                reason,
                state.match_score["red"],
                state.match_score["blue"],
            )

    async def record_events(self, state: GameState) -> None:
        """Debug/audit helper when needed; events are also in Redis/state JSON."""
        _ = json.dumps([e.model_dump() for e in state.events[-10:]])

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.close()
