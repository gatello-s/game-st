"""WebSocket layer: authenticated, per-recipient state projections."""

from __future__ import annotations

import asyncio
from typing import Any

import structlog
from fastapi import WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from .engine import GameError
from .models import Clue, GameConfig, Role
from .projection import project_state
from .service import (
    GameService,
    cmd_add_ai,
    cmd_clue,
    cmd_fill_ai,
    cmd_guess,
    cmd_next_round,
    cmd_pass,
    cmd_set_config,
    cmd_start,
)

log = structlog.get_logger()


class WSMessage(BaseModel):
    type: str
    clue_word: str | None = None
    number: int | None = None
    word: str | None = None
    team: str | None = None
    role: Role | None = None
    config: GameConfig | None = None


async def send_state(websocket: WebSocket, service: GameService, code: str, participant_id: str) -> None:
    state = await service.get_room(code)
    await websocket.send_json(
        {"type": "state", "state": project_state(state, participant_id)}
    )


async def handle_action(
    service: GameService,
    code: str,
    participant_id: str,
    msg: WSMessage,
) -> None:
    t = msg.type
    if t == "give_clue":
        if not msg.clue_word or msg.number is None:
            raise GameError("Потрібні clue_word і number", "invalid_payload")
        await cmd_clue(service, code, participant_id, Clue(clue_word=msg.clue_word, number=msg.number))
    elif t == "guess":
        if not msg.word:
            raise GameError("Потрібне слово word", "invalid_payload")
        await cmd_guess(service, code, participant_id, msg.word)
    elif t == "pass_turn":
        await cmd_pass(service, code, participant_id)
    elif t == "start_match":
        await cmd_start(service, code, participant_id)
    elif t == "next_round":
        await cmd_next_round(service, code, participant_id)
    elif t == "add_ai":
        await cmd_add_ai(service, code, participant_id, msg.team, msg.role)
    elif t == "fill_ai":
        await cmd_fill_ai(service, code, participant_id)
    elif t == "set_config":
        if msg.config is None:
            raise GameError("Потрібен config", "invalid_payload")
        await cmd_set_config(service, code, participant_id, msg.config)
    else:
        raise GameError(f"Невідома дія: {t}", "unknown_action")


async def websocket_endpoint(
    websocket: WebSocket,
    code: str,
    participant_id: str,
    service: GameService,
) -> None:
    await websocket.accept()
    code = code.upper()
    try:
        await send_state(websocket, service, code, participant_id)
    except GameError as exc:
        await websocket.send_json({"type": "error", "code": exc.code, "message": exc.message})
        await websocket.close()
        return

    async def _subscriber() -> None:
        async for _version in service.store.subscribe(code):
            await send_state(websocket, service, code, participant_id)

    sub_task = asyncio.create_task(_subscriber())

    try:
        while True:
            raw: Any = await websocket.receive_json()
            try:
                msg = WSMessage.model_validate(raw)
                if msg.type == "ping":
                    await websocket.send_json({"type": "pong"})
                    continue
                await handle_action(service, code, participant_id, msg)
            except GameError as exc:
                await websocket.send_json(
                    {"type": "error", "code": exc.code, "message": exc.message}
                )
            except Exception:
                log.exception("ws_action_error", room=code, action=raw)
                await websocket.send_json(
                    {"type": "error", "code": "internal", "message": "Внутрішня помилка"}
                )
    except WebSocketDisconnect:
        pass
    finally:
        sub_task.cancel()
        try:
            await sub_task
        except asyncio.CancelledError:
            pass
