"""FastAPI application: REST + WebSocket + background timer/AI supervisor."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import Any

import structlog
from fastapi import FastAPI, HTTPException, Request, Response, WebSocket
from pydantic import BaseModel, Field

from .config import Settings, get_settings
from .engine import GameError
from .models import GameConfig, Role
from .projection import project_state
from .service import GameService
from .store.base import GameStore
from .store.history import HistoryRepo
from .store.memory import MemoryStore
from .store.redis import RedisStore
from .ws import WSMessage, handle_action, websocket_endpoint

log = structlog.get_logger()

COOKIE_NAME = "gst_session"
COOKIE_MAX_AGE = 7 * 24 * 3600


class CreateRoomRequest(BaseModel):
    name: str = Field(min_length=1, max_length=32)
    team: str = "red"
    role: Role = Role.agent


class JoinRoomRequest(BaseModel):
    name: str = Field(min_length=1, max_length=32)
    team: str | None = None
    role: Role = Role.agent


class ActionRequest(WSMessage):
    pass


class ConfigRequest(BaseModel):
    config: GameConfig


def build_store(settings: Settings) -> GameStore:
    if settings.store_backend == "redis":
        return RedisStore(settings.redis_url)
    return MemoryStore()


def build_history(settings: Settings) -> HistoryRepo | None:
    if settings.history_backend == "postgres":
        return HistoryRepo(settings.postgres_dsn)
    return None


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    store = build_store(settings)
    history = build_history(settings)
    service = GameService(store, settings, history)
    ticker_task: asyncio.Task[None] | None = None

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        nonlocal ticker_task
        if history is not None:
            await history.connect()
        await service.dispatch_all()

        async def _ticker() -> None:
            while True:
                await asyncio.sleep(1.0)
                await service.tick()

        ticker_task = asyncio.create_task(_ticker())
        try:
            yield
        finally:
            if ticker_task is not None:
                ticker_task.cancel()
                try:
                    await ticker_task
                except asyncio.CancelledError:
                    pass
            if isinstance(store, RedisStore):
                await store.close()
            if history is not None:
                await history.close()

    app = FastAPI(title="Гострі язики — ігровий сервер", lifespan=lifespan)
    app.state.service = service
    app.state.settings = settings

    def _set_cookie(response: Response, code: str, participant_id: str, token: str) -> None:
        response.set_cookie(
            COOKIE_NAME,
            f"{code}:{participant_id}:{token}",
            httponly=True,
            samesite="lax",
            secure=settings.secure_cookie,
            path="/",
            max_age=COOKIE_MAX_AGE,
        )

    def _session(request: Request) -> tuple[str, str, str] | None:
        raw = request.cookies.get(COOKIE_NAME)
        if not raw:
            return None
        parts = raw.split(":", 2)
        return (parts[0], parts[1], parts[2]) if len(parts) == 3 else None

    def _format_error(exc: GameError) -> HTTPException:
        status = 401 if exc.code in {"unauthorized", "room_not_found"} else (
            403 if exc.code == "forbidden" else 400
        )
        return HTTPException(status_code=status, detail={"code": exc.code, "message": exc.message})

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "store": settings.store_backend}

    @app.post("/api/rooms")
    async def create_room(payload: CreateRoomRequest, response: Response) -> dict[str, Any]:
        try:
            state, participant = await service.create_room(payload.name, payload.team, payload.role)
        except GameError as exc:
            raise _format_error(exc) from exc
        _set_cookie(response, state.code, participant.id, participant.token)
        return {"state": project_state(state, participant.id)}

    @app.post("/api/rooms/{code}/join")
    async def join_room(code: str, payload: JoinRoomRequest, response: Response) -> dict[str, Any]:
        try:
            state, participant = await service.join_room(code, payload.name, payload.team, payload.role)
        except GameError as exc:
            raise _format_error(exc) from exc
        _set_cookie(response, state.code, participant.id, participant.token)
        return {"state": project_state(state, participant.id)}

    @app.get("/api/rooms/{code}/state")
    @app.get("/api/rooms/{code}/me")
    async def get_my_state(code: str, request: Request) -> dict[str, Any]:
        session = _session(request)
        if session is None:
            raise HTTPException(status_code=401, detail={"code": "unauthorized", "message": "Немає сесії"})
        session_code, pid, token = session
        if session_code != code.upper():
            raise HTTPException(status_code=401, detail={"code": "unauthorized", "message": "Інша кімната"})
        try:
            state, participant = await service.authenticate(code, pid, token)
        except GameError as exc:
            raise _format_error(exc) from exc
        return {"state": project_state(state, participant.id)}

    @app.post("/api/rooms/{code}/action")
    async def post_action(code: str, payload: ActionRequest, request: Request) -> dict[str, Any]:
        session = _session(request)
        if session is None:
            raise HTTPException(status_code=401, detail={"code": "unauthorized", "message": "Немає сесії"})
        session_code, pid, token = session
        if session_code != code.upper():
            raise HTTPException(status_code=401, detail={"code": "unauthorized", "message": "Інша кімната"})
        try:
            await service.authenticate(code, pid, token)
            await handle_action(service, code, pid, payload)
            state = await service.get_room(code)
        except GameError as exc:
            raise _format_error(exc) from exc
        return {"state": project_state(state, pid)}

    @app.websocket("/ws/rooms/{code}")
    async def ws_room(websocket: WebSocket, code: str) -> None:
        raw = websocket.cookies.get(COOKIE_NAME)
        if not raw:
            await websocket.close(code=4401)
            return
        parts = raw.split(":", 2)
        if len(parts) != 3 or parts[0] != code.upper():
            await websocket.close(code=4401)
            return
        _, pid, token = parts
        try:
            await service.authenticate(code, pid, token)
        except GameError:
            await websocket.close(code=4401)
            return
        await websocket_endpoint(websocket, code, pid, service)

    return app


app = create_app()
