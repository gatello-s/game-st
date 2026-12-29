"""AI decision-making: one model, two different prompts and visibility levels."""

from __future__ import annotations

import asyncio
import json
import random
import re
import time
from typing import Any

import structlog

from ..config import Settings
from ..engine import validate_clue
from ..llm_provider import clean_model_text, get_chat_model
from ..models import TEAM_LABELS, Clue, GameState, Participant
from .prompts import (
    JSON_MASTER_INSTRUCTIONS,
    JSON_PLAYER_INSTRUCTIONS,
    build_master_feedback,
    build_master_prompt,
    build_player_prompt,
    validate_player_action,
)

log = structlog.get_logger()


def _extract_json_object(text: str) -> dict[str, Any]:
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, flags=re.DOTALL)
    if fenced:
        text = fenced.group(1)
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError(f"У відповіді моделі немає JSON: {text[:200]!r}")
    return json.loads(text[start: end + 1])


def _invoke_json(prompt: str, settings: Settings) -> dict[str, Any]:
    model = get_chat_model(temperature=0.5, timeout=30.0)

    def _call() -> dict[str, Any]:
        message = model.invoke(prompt)
        raw = clean_model_text(message.content)
        return _extract_json_object(raw)

    # LangChain calls are synchronous; run in a thread so the event loop stays free.
    return asyncio.run(asyncio.wait_for(asyncio.to_thread(_call), timeout=settings.ai_timeout_seconds))


def _fallback_master_clue(state: GameState) -> Clue:
    """Guaranteed-valid clue if the LLM is unavailable or keeps failing."""
    team = state.active_team
    remaining = [
        (idx, card.word)
        for idx, card in enumerate(state.board)
        if card.color == team and idx not in state.revealed
    ]
    if not remaining:
        raise RuntimeError("Немає відкритих карт команди для підказки")
    board_words = {card.word.lower() for card in state.board}
    clue_pool = [
        "подорож", "тепло", "дружба", "сила", "світло", "таємниця", "шлях", "дім",
        "вода", "небо", "корінь", "ритуал", "весна", "осінь", "ехо", "вузол",
    ]
    word = next((w for w in clue_pool if w not in board_words), "асоціація")
    chosen = random.SystemRandom().choice(remaining)
    return Clue(
        clue_word=word,
        number=1,
        target_cards=[chosen[1]],
        explanation="резервна підказка (модель недоступна)",
    )


def decide_master_clue(state: GameState, settings: Settings) -> Clue:
    """Ask the LLM for a valid spymaster clue; retry with corrective feedback."""
    prompt = build_master_prompt(state)
    last_error = "невідома помилка"
    for attempt in range(1, settings.ai_max_retries + 1):
        try:
            payload = _invoke_json(prompt + JSON_MASTER_INSTRUCTIONS, settings)
            if isinstance(payload.get("target_cards"), str):
                payload["target_cards"] = [
                    part.strip() for part in payload["target_cards"].split(",") if part.strip()
                ]
            if isinstance(payload.get("number"), str):
                payload["number"] = int(payload["number"])
            clue = Clue.model_validate(payload)
            problems = validate_clue(clue, state)
            if not problems:
                log.info(
                    "ai_master_clue",
                    room=state.code,
                    team=state.active_team,
                    clue_word=clue.clue_word,
                    number=clue.number,
                    attempt=attempt,
                    target_cards=clue.target_cards,
                )
                return clue
            last_error = "; ".join(problems)
            log.warning("ai_master_invalid_clue", room=state.code,
                        attempt=attempt, problems=problems, target_cards=clue.target_cards,)
            prompt = build_master_prompt(
                state) + build_master_feedback(state, clue, problems)
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
            log.warning("ai_master_error", room=state.code,
                        attempt=attempt, error=last_error)
            if attempt < settings.ai_max_retries:
                time.sleep(min(2 * attempt, 8))
    log.error("ai_master_fallback", room=state.code, reason=last_error)
    return _fallback_master_clue(state)


def decide_player_guess(
    state: GameState, actor: Participant, settings: Settings
) -> str | None:
    """Decide a word to guess, or None to pass. Sees ONLY the agent's public projection."""
    prompt = build_player_prompt(state, actor)
    error = "невідома помилка"
    for attempt in range(1, min(settings.ai_max_retries, 3) + 1):
        try:
            payload = _invoke_json(prompt + JSON_PLAYER_INSTRUCTIONS, settings)
            word, error = validate_player_action(state, payload)
            if error is None:
                log.info(
                    "ai_player_guess",
                    room=state.code,
                    actor=actor.id,
                    word=word or "<pass>",
                    attempt=attempt,
                )
                return word
            prompt = build_player_prompt(
                state, actor) + f"\n\nПопередня відповідь помилкова: {error}. Спробуй ще раз."
        except Exception as exc:  # noqa: BLE001
            error = str(exc)
            log.warning("ai_player_error", room=state.code,
                        attempt=attempt, error=error)
    log.error("ai_player_fallback", room=state.code,
              reason=error, team=TEAM_LABELS[actor.team])
    # Fallback: pick any unrevealed word (never pass unless nothing is left).
    unrevealed = [card.word for idx, card in enumerate(
        state.board) if idx not in state.revealed]
    return random.SystemRandom().choice(unrevealed) if unrevealed else None
