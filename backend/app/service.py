"""Application service: room commands, locking, timers and AI scheduling."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from typing import Any

import structlog

from .ai.actor import decide_master_clue, decide_player_guess
from .config import Settings
from .engine import (
    GameError,
    add_ai,
    apply_timeout,
    create_game,
    fill_ai,
    give_clue,
    guess,
    join_game,
    maybe_auto_next_round,
    new_room_code,
    next_round,
    pass_turn,
    start_match,
    update_config,
)
from .models import Clue, GameConfig, GameState, Participant, Phase, Role
from .store.base import GameStore
from .store.history import HistoryRepo

log = structlog.get_logger()


class GameService:
    def __init__(
        self,
        store: GameStore,
        settings: Settings,
        history: HistoryRepo | None = None,
    ) -> None:
        self.store = store
        self.settings = settings
        self.history = history
        self._ai_inflight: set[tuple[str, int]] = set()

    async def _resolve_code(self, code: str) -> str:
        return code.strip().upper()

    async def create_room(
        self, host_name: str, team: str = "red", role: Role = Role.agent
    ) -> tuple[GameState, Participant]:
        async with self.store.lock("__create__"):
            for _ in range(10):
                code = new_room_code()
                if await self.store.get(code) is None:
                    break
            else:
                raise GameError("Не вдалося виділити код кімнати", "no_code")
            state = create_game(code, host_name, team, role)
            await self.store.save(state)
            return state, state.participants[0]

    async def get_room(self, code: str) -> GameState:
        state = await self.store.get(await self._resolve_code(code))
        if state is None:
            raise GameError("Кімнату не знайдено", "room_not_found")
        return state

    async def authenticate(self, code: str, participant_id: str, token: str) -> tuple[GameState, Participant]:
        state = await self.get_room(code)
        participant = state.by_token(participant_id, token)
        if participant is None:
            raise GameError("Сесію не знайдено — приєднайтесь знову", "unauthorized")
        return state, participant

    async def join_room(
        self, code: str, name: str, team: str | None = None, role: Role = Role.agent
    ) -> tuple[GameState, Participant]:
        code = await self._resolve_code(code)
        async with self.store.lock(code):
            state = await self.get_room(code)
            participant = join_game(state, name, team, role)
            await self.store.save(state)
            return state, participant

    async def command(
        self, code: str, actor_id: str, action: Callable[[GameState], Any], *args: Any
    ) -> GameState:
        code = await self._resolve_code(code)
        async with self.store.lock(code):
            state = await self.get_room(code)
            if state.get_participant(actor_id) is None:
                raise GameError("Ви не учасник цієї кімнати", "unauthorized")
            apply_timeout(state)
            result = action(state, actor_id, *args)
            await self._record_round_if_finished(state)
            await self.store.save(state)
            await self.maybe_dispatch_ai(code)
            return result if isinstance(result, GameState) else state

    async def _record_round_if_finished(self, state: GameState) -> None:
        if self.history is None:
            return
        round_events = [e for e in state.events if e.kind == "round_won"]
        if not round_events:
            return
        last = round_events[-1]
        if last.seq <= state.last_recorded_round_seq:
            return
        await self.history.record_round(state, str(last.data.get("reason", "")))
        state.last_recorded_round_seq = last.seq

    async def tick(self) -> None:
        """Periodic timer and intermission check across all rooms."""
        now = time.time()
        for code in await self.store.codes():
            try:
                async with self.store.lock(code):
                    state = await self.store.get(code)
                    if state is None:
                        continue
                    changed = apply_timeout(state, now)
                    changed |= maybe_auto_next_round(state, now, self.settings.round_intermission_seconds)
                    if changed:
                        await self._record_round_if_finished(state)
                        await self.store.save(state)
                        await self.maybe_dispatch_ai(code)
            except Exception:
                log.exception("tick_error", room=code)

    async def dispatch_all(self) -> None:
        for code in await self.store.codes():
            await self.maybe_dispatch_ai(code)

    async def maybe_dispatch_ai(self, code: str) -> None:
        state = await self.store.get(code)
        if state is None:
            return
        actor = state.current_actor()
        if actor is None or not actor.is_ai:
            return
        key = (code, state.version)
        if key in self._ai_inflight:
            return
        self._ai_inflight.add(key)
        asyncio.create_task(self._run_ai(code, state.version, key))

    async def _run_ai(self, code: str, version: int, key: tuple[str, int]) -> None:
        try:
            await asyncio.sleep(0.6)  # let the UI render "ШІ думає..."
            snapshot = await self.store.get(code)
            if snapshot is None or snapshot.version != version:
                return
            actor = snapshot.current_actor()
            if actor is None or not actor.is_ai:
                return

            if snapshot.phase == Phase.clue:
                clue: Clue = await asyncio.to_thread(decide_master_clue, snapshot, self.settings)
                action: Callable[..., Any] = give_clue
                args: tuple[Any, ...] = (clue,)
            elif snapshot.phase == Phase.guessing:
                word: str | None = await asyncio.to_thread(decide_player_guess, snapshot, actor, self.settings)
                if word is None:
                    action, args = pass_turn, ()
                else:
                    action, args = guess, (word,)
            else:
                return

            async with self.store.lock(code):
                state = await self.store.get(code)
                if state is None or state.version != version:
                    return  # someone else acted meanwhile (e.g. human timeout)
                current = state.current_actor()
                if current is None or current.id != actor.id:
                    return
                apply_timeout(state)
                if state.current_actor() is None or state.current_actor().id != actor.id:  # type: ignore[union-attr]
                    return
                action(state, actor.id, *args)
                await self._record_round_if_finished(state)
                await self.store.save(state)
                await self.maybe_dispatch_ai(code)
        except GameError as exc:
            log.warning("ai_action_rejected", room=code, error=exc.message)
        except Exception:
            log.exception("ai_action_failed", room=code)
        finally:
            self._ai_inflight.discard(key)


# Command wrappers used by REST and WebSocket layers.
async def cmd_set_config(service: GameService, code: str, actor_id: str, config: GameConfig) -> GameState:
    return await service.command(code, actor_id, update_config, config)


def _host_fill_ai(state: GameState, actor_id: str) -> None:
    if actor_id != state.host_id:
        raise GameError("ШІ додає лише хост", "forbidden")
    if state.phase != Phase.lobby:
        raise GameError("ШІ можна додавати лише в лобі", "invalid_phase")
    fill_ai(state)


async def cmd_fill_ai(service: GameService, code: str, actor_id: str) -> GameState:
    return await service.command(code, actor_id, _host_fill_ai)


def _host_add_ai(
    state: GameState, actor_id: str, team: str | None, role: Role | None
) -> Participant:
    if actor_id != state.host_id:
        raise GameError("ШІ додає лише хост", "forbidden")
    return add_ai(state, team, role)


async def cmd_add_ai(
    service: GameService, code: str, actor_id: str, team: str | None, role: Role | None
) -> GameState:
    return await service.command(code, actor_id, _host_add_ai, team, role)


async def cmd_start(service: GameService, code: str, actor_id: str) -> GameState:
    return await service.command(code, actor_id, start_match)


async def cmd_clue(service: GameService, code: str, actor_id: str, clue: Clue) -> GameState:
    return await service.command(code, actor_id, give_clue, clue)


async def cmd_guess(service: GameService, code: str, actor_id: str, word: str) -> GameState:
    return await service.command(code, actor_id, guess, word)


async def cmd_pass(service: GameService, code: str, actor_id: str) -> GameState:
    return await service.command(code, actor_id, pass_turn)


async def cmd_next_round(service: GameService, code: str, actor_id: str) -> GameState:
    return await service.command(code, actor_id, next_round)
