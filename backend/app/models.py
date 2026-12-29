"""Core domain models for the game."""

from __future__ import annotations

import secrets
import time
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field

RED = "red"
BLUE = "blue"
POLICE = "police"
GREY = "grey"

TEAMS: tuple[str, str] = (RED, BLUE)
OTHER_TEAM: dict[str, str] = {RED: BLUE, BLUE: RED}
TEAM_LABELS: dict[str, str] = {RED: "ЧЕРВОНІ", BLUE: "СИНІ"}
TEAM_SIZES: dict[str, int] = {RED: 8, BLUE: 7}
TIMER_OPTIONS: tuple[int, ...] = (0, 60, 180, 300, 600)  # 0 / 1 / 3 / 5 / 10 хв у секундах


class Role(str, Enum):
    master = "master"
    agent = "agent"


class Phase(str, Enum):
    lobby = "lobby"
    clue = "clue"
    guessing = "guessing"
    round_end = "round_end"
    match_end = "match_end"


class Card(BaseModel):
    word: str
    color: str


class Clue(BaseModel):
    """Structured clue returned by a spymaster (human or AI)."""

    clue_word: str = Field(description="Одне слово-підказка українською, якого немає на полі")
    number: int = Field(ge=1, description="Скільки карт команди пов'язані з підказкою")
    # AI-only fields, never sent to agents.
    target_cards: list[str] = Field(default_factory=list)
    explanation: str = ""


class HumanClue(BaseModel):
    """Human masters only provide a word and a number."""

    clue_word: str
    number: int = Field(ge=1)


class GameConfig(BaseModel):
    team_size: int = Field(default=2, ge=2, le=8)
    wins_to_win: int = Field(default=1, ge=1, le=5)
    timer_seconds: Literal[0, 60, 180, 300, 600] = 0


class Participant(BaseModel):
    id: str
    token: str
    name: str
    team: str
    role: Role
    is_ai: bool = False
    joined_at: float = Field(default_factory=time.time)

    def public(self, *, host_id: str, is_current_actor: bool = False) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "team": self.team,
            "role": self.role.value,
            "is_ai": self.is_ai,
            "is_host": self.id == host_id,
            "is_current_actor": is_current_actor,
        }


class GameEvent(BaseModel):
    seq: int
    at: float
    kind: str
    team: str | None = None
    actor: str | None = None
    text: str
    data: dict[str, Any] = Field(default_factory=dict)


class GameState(BaseModel):
    code: str
    config: GameConfig = Field(default_factory=GameConfig)
    host_id: str
    participants: list[Participant] = Field(default_factory=list)
    phase: Phase = Phase.lobby
    match_score: dict[str, int] = Field(default_factory=lambda: {RED: 0, BLUE: 0})
    round_number: int = 0
    starting_team: str = RED
    active_team: str = RED
    board: list[Card] = Field(default_factory=list)
    revealed: dict[int, str] = Field(default_factory=dict)  # index -> revealed colour
    revealed_by: dict[int, str] = Field(default_factory=dict)  # index -> team that revealed
    clue: Clue | None = None
    clue_by: str | None = None
    guesses_left: int = 0
    turn_guesses: list[str] = Field(default_factory=list)
    agent_cursor: dict[str, int] = Field(default_factory=lambda: {RED: 0, BLUE: 0})
    events: list[GameEvent] = Field(default_factory=list)
    event_seq: int = 0
    last_recorded_round_seq: int = 0
    round_winner: str | None = None
    match_winner: str | None = None
    round_end_at: float | None = None
    deadline: float | None = None
    deadline_key: str | None = None
    version: int = 0
    created_at: float = Field(default_factory=time.time)
    updated_at: float = Field(default_factory=time.time)

    def bump(self) -> None:
        self.version += 1
        self.updated_at = time.time()

    def emit(
        self,
        kind: str,
        text: str,
        *,
        team: str | None = None,
        actor: str | None = None,
        data: dict[str, Any] | None = None,
    ) -> None:
        self.event_seq += 1
        self.events.append(
            GameEvent(
                seq=self.event_seq,
                at=time.time(),
                kind=kind,
                team=team,
                actor=actor,
                text=text,
                data=data or {},
            )
        )
        if len(self.events) > 100:
            self.events = self.events[-100:]

    def get_participant(self, participant_id: str) -> Participant | None:
        return next((p for p in self.participants if p.id == participant_id), None)

    def by_token(self, participant_id: str, token: str) -> Participant | None:
        participant = self.get_participant(participant_id)
        if participant is None or not secrets.compare_digest(participant.token, token):
            return None
        return participant

    def master_of(self, team: str) -> Participant | None:
        return next(
            (p for p in self.participants if p.team == team and p.role == Role.master),
            None,
        )

    def agents_of(self, team: str) -> list[Participant]:
        return [p for p in self.participants if p.team == team and p.role == Role.agent]

    def team_participants(self, team: str) -> list[Participant]:
        return [p for p in self.participants if p.team == team]

    def current_agent(self, team: str | None = None) -> Participant | None:
        team = team or self.active_team
        agents = self.agents_of(team)
        if not agents:
            return None
        return agents[self.agent_cursor[team] % len(agents)]

    def remaining_cards(self, team: str) -> int:
        return sum(
            1
            for idx, card in enumerate(self.board)
            if card.color == team and idx not in self.revealed
        )

    def current_actor(self) -> Participant | None:
        if self.phase == Phase.clue:
            return self.master_of(self.active_team)
        if self.phase == Phase.guessing:
            return self.current_agent(self.active_team)
        return None
