"""Per-role state projection.

This is the single place where hidden card colours can leave the server.
Only participants with role == master receive ``color`` for unrevealed cards.
"""

from __future__ import annotations

import time
from typing import Any

from .models import TEAM_LABELS, GameState, Phase, Role


def project_state(state: GameState, viewer_id: str | None, now: float | None = None) -> dict[str, Any]:
    now = now if now is not None else time.time()
    viewer = state.get_participant(viewer_id) if viewer_id else None
    is_master_view = viewer is not None and viewer.role == Role.master
    actor = state.current_actor()

    board: list[dict[str, Any]] = []
    for idx, card in enumerate(state.board):
        cell: dict[str, Any] = {
            "index": idx,
            "word": card.word,
            "revealed_color": state.revealed.get(idx),
            "revealed_by": state.revealed_by.get(idx),
        }
        if is_master_view:
            cell["color"] = card.color
        board.append(cell)

    participants = [
        p.public(host_id=state.host_id, is_current_actor=actor is not None and p.id == actor.id)
        for p in state.participants
    ]

    can = {
        "set_config": viewer is not None and viewer.id == state.host_id and state.phase == Phase.lobby,
        "start_match": viewer is not None and viewer.id == state.host_id and state.phase == Phase.lobby,
        "add_ai": viewer is not None and viewer.id == state.host_id and state.phase == Phase.lobby,
        "next_round": viewer is not None and viewer.id == state.host_id and state.phase == Phase.round_end,
        "give_clue": (
            actor is not None
            and viewer is not None
            and actor.id == viewer.id
            and actor.role == Role.master
            and state.phase == Phase.clue
        ),
        "guess": (
            actor is not None
            and viewer is not None
            and actor.id == viewer.id
            and actor.role == Role.agent
            and state.phase == Phase.guessing
        ),
        "pass_turn": (
            state.phase == Phase.guessing
            and viewer is not None
            and (
                (actor is not None and actor.id == viewer.id)
                or (
                    state.master_of(state.active_team) is not None
                    and state.master_of(state.active_team).id == viewer.id  # type: ignore[union-attr]
                )
            )
        ),
    }

    return {
        "code": state.code,
        "version": state.version,
        "phase": state.phase.value,
        "config": state.config.model_dump(),
        "participants": participants,
        "me": (
            viewer.public(
                host_id=state.host_id,
                is_current_actor=actor is not None and viewer.id == actor.id,
            )
            if viewer
            else None
        ),
        "is_master_view": is_master_view,
        "board": board,
        "active_team": state.active_team,
        "active_team_label": TEAM_LABELS[state.active_team],
        "starting_team": state.starting_team,
        "round_number": state.round_number,
        "match_score": state.match_score,
        "round_winner": state.round_winner,
        "match_winner": state.match_winner,
        "round_end_at": state.round_end_at,
        "clue": (
            {"word": state.clue.clue_word, "number": state.clue.number, "by": state.clue_by}
            if state.clue and state.phase in (Phase.clue, Phase.guessing)
            else None
        ),
        "guesses_left": state.guesses_left,
        "turn_guesses": state.turn_guesses,
        "current_actor": (
            {
                "id": actor.id,
                "name": actor.name,
                "team": actor.team,
                "role": actor.role.value,
                "is_ai": actor.is_ai,
            }
            if actor
            else None
        ),
        "deadline": state.deadline,
        "now": now,
        "events": [e.model_dump() for e in state.events[-40:]],
        "can": can,
    }
