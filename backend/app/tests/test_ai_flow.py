"""End-to-end check of the AI dispatcher with a stubbed LLM."""

from __future__ import annotations

import asyncio

import app.ai.actor as actor_module
import pytest
from app.config import Settings
from app.engine import fill_ai, start_match
from app.models import BLUE, RED, Role
from app.service import GameService
from app.store.memory import MemoryStore


def _stub_invoke(prompt: str, _settings: Settings) -> dict:
    if "спаймастер" in prompt:
        line = next(line for line in prompt.splitlines() if line.startswith("СВОЇ НЕВІДКРИТІ"))
        word = line.split(": ", 1)[1].split(",")[0].strip()
        return {
            "clue_word": "асоціація",
            "number": 1,
            "target_cards": [word],
            "explanation": "тест",
        }
    return {"pass": True}


@pytest.mark.asyncio
async def test_ai_master_and_ai_agent_act_without_blocking(monkeypatch):
    monkeypatch.setattr(actor_module, "_invoke_json", _stub_invoke)
    settings = Settings(store_backend="memory", history_backend="none")
    service = GameService(MemoryStore(), settings)

    state, _host = await service.create_room("Хост", team=BLUE, role=Role.agent)
    code = state.code
    fill_ai(state)
    start_match(state, state.host_id)
    await service.store.save(state)
    await service.maybe_dispatch_ai(code)

    # RED is entirely AI: AI master gives a clue, then AI agent passes the turn to BLUE.
    for _ in range(60):
        current = await service.store.get(code)
        assert current is not None
        if current.active_team == BLUE and current.phase == "clue":
            break
        await asyncio.sleep(0.1)
    else:
        pytest.fail("ШІ не передав хід команді BLUE за відведений час")

    assert current.match_score == {RED: 0, BLUE: 0}
    assert any(e.kind == "clue_given" for e in current.events)
    assert any(e.kind == "turn_passed" for e in current.events)
