"""Configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    store_backend: str = "memory"  # memory | redis
    history_backend: str = "none"  # none | postgres
    redis_url: str = "redis://redis:6379/0"
    postgres_dsn: str = "postgresql://sharp:sharp@postgres:5432/sharp"
    secure_cookie: bool = False
    round_intermission_seconds: float = 10.0
    ai_max_retries: int = 4
    ai_timeout_seconds: float = 45.0
    max_rooms: int = 200


def get_settings() -> Settings:
    return Settings(
        store_backend=os.getenv("STORE_BACKEND", "memory").strip().lower(),
        history_backend=os.getenv("HISTORY_BACKEND", "none").strip().lower(),
        redis_url=os.getenv("REDIS_URL", "redis://redis:6379/0"),
        postgres_dsn=os.getenv("POSTGRES_DSN", "postgresql://sharp:sharp@postgres:5432/sharp"),
        secure_cookie=os.getenv("SECURE_COOKIE", "false").strip().lower() in {"1", "true", "yes"},
        round_intermission_seconds=float(os.getenv("ROUND_INTERMISSION_SECONDS", "10")),
        ai_max_retries=int(os.getenv("AI_MAX_RETRIES", "4")),
        ai_timeout_seconds=float(os.getenv("AI_TIMEOUT_SECONDS", "45")),
        max_rooms=int(os.getenv("MAX_ROOMS", "200")),
    )
