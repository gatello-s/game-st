"""Authoritative game rules and state transitions.

All functions mutate a GameState in place; callers hold the room lock.
"""

from __future__ import annotations

import random
import secrets
import time
from typing import Any

from .models import (
    BLUE,
    GREY,
    OTHER_TEAM,
    POLICE,
    RED,
    TEAM_LABELS,
    Card,
    Clue,
    GameConfig,
    GameState,
    Participant,
    Phase,
    Role,
)
from .words import WORD_POOL


class GameError(Exception):
    """User-visible rule violation."""

    def __init__(self, message: str, code: str = "invalid_action") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


def new_room_code() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(6))


def _new_token() -> str:
    return secrets.token_urlsafe(24)


def _ai_name(team: str, role: Role, index: int) -> str:
    if role == Role.master:
        return f"ШІ-майстер ({TEAM_LABELS[team].lower()})"
    return f"ШІ-гравець {index} ({TEAM_LABELS[team].lower()})"


def create_game(code: str, host_name: str, team: str = RED, role: Role = Role.agent) -> GameState:
    host = Participant(
        id=secrets.token_urlsafe(9),
        token=_new_token(),
        name=host_name.strip()[:32] or "Хост",
        team=team if team in OTHER_TEAM else RED,
        role=role if role in Role else Role.agent,
    )
    now = time.time()
    state = GameState(code=code, host_id=host.id, participants=[
                      host], created_at=now, updated_at=now)
    state.emit("room_created", f"{host.name} створив кімнату", actor=host.id)
    state.bump()
    return state


def join_game(
    state: GameState,
    name: str,
    team: str | None = None,
    role: Role = Role.agent,
) -> Participant:
    if state.phase != Phase.lobby:
        raise GameError(
            "Гру вже розпочато — приєднання неможливе", "game_started")

    cleaned = name.strip()[:32] or "Гравець"
    if team is not None and team not in OTHER_TEAM:
        raise GameError("Невідома команда", "invalid_team")

    if team is None:
        counts = {t: len(state.team_participants(t)) for t in OTHER_TEAM}
        team = min(OTHER_TEAM, key=lambda t: (counts[t], t == BLUE))

    if len(state.team_participants(team)) >= state.config.team_size:
        raise GameError(
            f"Команда {TEAM_LABELS[team]} вже заповнена", "team_full")

    actual_role = role
    if role == Role.master and state.master_of(team) is not None:
        actual_role = Role.agent

    participant = Participant(
        id=secrets.token_urlsafe(9),
        token=_new_token(),
        name=cleaned,
        team=team,
        role=actual_role,
    )
    state.participants.append(participant)
    state.emit(
        "player_joined",
        f"{participant.name} приєднався до {TEAM_LABELS[team]} "
        f"({'майстер' if actual_role == Role.master else 'гравець'})",
        team=team,
        actor=participant.id,
    )
    state.bump()
    return participant


def update_config(state: GameState, actor_id: str, config: GameConfig) -> None:
    if actor_id != state.host_id:
        raise GameError("Налаштування може змінювати лише хост", "forbidden")
    if state.phase != Phase.lobby:
        raise GameError("Налаштування доступні лише в лобі", "invalid_phase")
    state.config = config
    # Keep humans; trim AI participants to fit the new team_size.
    humans = [p for p in state.participants if not p.is_ai]
    kept_ai: list[Participant] = []
    for team in OTHER_TEAM:
        masters = [p for p in state.participants if p.is_ai and p.team ==
                   team and p.role == Role.master]
        agents = [p for p in state.participants if p.is_ai and p.team ==
                  team and p.role == Role.agent]
        kept_ai.extend(masters[:1])
        kept_ai.extend(agents[: config.team_size - 1])
    state.participants = humans + kept_ai
    timer_label = f"{config.timer_seconds // 60} хв" if config.timer_seconds else "вимкнено"
    state.emit(
        "config_updated",
        f"Налаштування: {config.team_size} гравців, до {config.wins_to_win} перемог, "
        f"таймер {timer_label}",
        actor=actor_id,
    )
    state.bump()


def add_ai(state: GameState, team: str | None = None, role: Role | None = None) -> Participant:
    """Add one AI participant to the most under-filled slot."""
    if state.phase != Phase.lobby:
        raise GameError("ШІ можна додавати лише в лобі", "invalid_phase")

    candidates: list[tuple[str, Role]] = []
    if team is not None and role is not None:
        candidates = [(team, role)]
    elif team is not None:
        candidates = [(team, Role.master), (team, Role.agent)]
    else:
        for t in sorted(OTHER_TEAM, key=lambda x: len(state.team_participants(x))):
            candidates.extend([(t, Role.master), (t, Role.agent)])

    for t, r in candidates:
        if t not in OTHER_TEAM:
            continue
        team_members = state.team_participants(t)
        if len(team_members) >= state.config.team_size:
            continue
        if r == Role.master and state.master_of(t) is not None:
            continue
        if r == Role.agent and len(state.agents_of(t)) >= state.config.team_size - 1:
            continue
        agent_num = len(state.agents_of(t)) + 1 if r == Role.agent else 0
        ai = Participant(
            id=secrets.token_urlsafe(9),
            token=_new_token(),
            name=_ai_name(t, r, agent_num),
            team=t,
            role=r,
            is_ai=True,
        )
        state.participants.append(ai)
        state.emit(
            "ai_added",
            f"Додано {ai.name}",
            team=t,
            actor=ai.id,
        )
        state.bump()
        return ai

    raise GameError("Немає вільних місць для ШІ", "no_free_slot")


def fill_ai(state: GameState) -> None:
    """Fill both teams up to team_size (1 master + team_size-1 agents)."""
    for team in OTHER_TEAM:
        while state.master_of(team) is None and len(state.team_participants(team)) < state.config.team_size:
            add_ai(state, team, Role.master)
        while len(state.agents_of(team)) < state.config.team_size - 1:
            add_ai(state, team, Role.agent)


def start_match(state: GameState, actor_id: str) -> None:
    if actor_id != state.host_id:
        raise GameError("Почати гру може лише хост", "forbidden")
    if state.phase != Phase.lobby:
        raise GameError("Гра вже розпочата", "invalid_phase")
    fill_ai(state)
    for team in OTHER_TEAM:
        if len(state.team_participants(team)) != state.config.team_size:
            raise GameError(
                "Команди мають бути однакового розміру", "teams_not_equal")
        if state.master_of(team) is None:
            raise GameError(
                f"У команді {TEAM_LABELS[team]} немає майстра", "no_master")
        if not state.agents_of(team):
            raise GameError(
                f"У команді {TEAM_LABELS[team]} немає гравців", "no_agents")

    state.match_score = {RED: 0, BLUE: 0}
    state.round_number = 0
    state.starting_team = RED
    emit_fn = state.emit
    emit_fn("match_started",
            f"Матч розпочато (до {state.config.wins_to_win} перемог)")
    start_round(state)


def build_random_board(starting_team: str) -> list[Card]:
    """25 words with 8/7 team cards, 1 police, 9 neutral."""
    words = random.SystemRandom().sample(list(WORD_POOL), 25)
    other = OTHER_TEAM[starting_team]
    colors = [starting_team] * 8 + [other] * 7 + [POLICE] + [GREY] * 9
    random.SystemRandom().shuffle(colors)
    return [Card(word=w, color=c) for w, c in zip(words, colors)]


def start_round(state: GameState) -> None:
    state.round_number += 1
    state.board = build_random_board(state.starting_team)
    state.revealed = {}
    state.revealed_by = {}
    state.clue = None
    state.clue_by = None
    state.guesses_left = 0
    state.turn_guesses = []
    state.agent_cursor = {RED: 0, BLUE: 0}
    state.active_team = state.starting_team
    state.round_winner = None
    state.match_winner = None
    state.round_end_at = None
    state.phase = Phase.clue
    state.deadline = None
    state.deadline_key = None
    state.emit(
        "round_started",
        f"Раунд {state.round_number}: стартує {TEAM_LABELS[state.starting_team]}",
        team=state.starting_team,
    )
    refresh_deadline(state)
    state.bump()


def refresh_deadline(state: GameState, now: float | None = None) -> None:
    """Set a deadline only when the acting human changes (no timer resets on spam)."""
    now = now if now is not None else time.time()
    actor = state.current_actor()
    key = f"{state.phase.value}:{state.active_team}:{actor.id if actor else '-'}"
    if key == state.deadline_key:
        return
    state.deadline_key = key
    if (
        state.config.timer_seconds
        and state.phase in (Phase.clue, Phase.guessing)
        and actor is not None
        and not actor.is_ai
    ):
        state.deadline = now + state.config.timer_seconds
    else:
        state.deadline = None


def validate_clue(clue: Clue, state: GameState) -> list[str]:
    problems: list[str] = []
    words_lower = {card.word.lower() for card in state.board}
    remaining = state.remaining_cards(state.active_team)

    word = clue.clue_word.strip()
    if not word:
        problems.append("порожнє слово-підказка")
    elif len(word.split()) != 1:
        problems.append(f"підказка має бути одним словом ({word})")
    elif word.lower() in words_lower:
        problems.append(f"підказка збігається зі словом на полі ({word})")

    if not 1 <= clue.number <= remaining:
        problems.append(f"число має бути від 1 до {remaining}")

    if clue.target_cards:
        if clue.number != len(clue.target_cards):
            problems.append("number не збігається з кількістю target_cards")
        seen: set[str] = set()
        for target in clue.target_cards:
            key = target.strip().lower()
            if key in seen:
                problems.append(f"дубль у target_cards: {target}")
            seen.add(key)
            index = _find_card_index(state, target)
            if index is None:
                problems.append(f"немає на полі: {target}")
            elif state.board[index].color != state.active_team:
                problems.append(f"не карта команди: {target}")
            elif index in state.revealed:
                problems.append(f"карта вже відкрита: {target}")
    return problems


def _find_card_index(state: GameState, word: str) -> int | None:
    key = word.strip().lower()
    return next((i for i, card in enumerate(state.board) if card.word.lower() == key), None)


def give_clue(state: GameState, actor_id: str, clue: Clue) -> None:
    if state.phase != Phase.clue:
        raise GameError("Зараз не фаза підказки", "invalid_phase")
    master = state.master_of(state.active_team)
    if master is None or master.id != actor_id:
        raise GameError(
            f"Підказку дає майстер {TEAM_LABELS[state.active_team]}", "forbidden")

    problems = validate_clue(clue, state)
    if problems:
        raise GameError("; ".join(problems), "invalid_clue")

    state.clue = Clue(clue_word=clue.clue_word.strip(), number=clue.number)
    state.clue_by = actor_id
    state.guesses_left = clue.number + 1
    state.turn_guesses = []
    state.phase = Phase.guessing
    state.emit(
        "clue_given",
        f"{TEAM_LABELS[state.active_team]}: підказка «{state.clue.clue_word}» · {state.clue.number} "
        f"(до {state.guesses_left} спроб)",
        team=state.active_team,
        actor=actor_id,
    )
    refresh_deadline(state)
    state.bump()


def switch_turn(state: GameState, now: float | None = None) -> None:
    state.active_team = OTHER_TEAM[state.active_team]
    state.phase = Phase.clue
    state.clue = None
    state.clue_by = None
    state.guesses_left = 0
    state.turn_guesses = []
    state.emit(
        "turn_switched",
        f"Хід переходить до {TEAM_LABELS[state.active_team]}",
        team=state.active_team,
    )
    refresh_deadline(state, now)
    state.bump()


def _finish_round(state: GameState, winner: str, reason: str) -> None:
    state.match_score[winner] = state.match_score.get(winner, 0) + 1
    state.round_winner = winner
    state.emit(
        "round_won",
        f"{TEAM_LABELS[winner]} виграли раунд ({reason}). Рахунок "
        f"{state.match_score[RED]}:{state.match_score[BLUE]}",
        team=winner,
        data={"reason": reason},
    )
    if state.match_score[winner] >= state.config.wins_to_win:
        state.match_winner = winner
        state.phase = Phase.match_end
        state.deadline = None
        state.emit(
            "match_won", f"🏆 Перемога в матчі: {TEAM_LABELS[winner]}!", team=winner)
    else:
        state.phase = Phase.round_end
        state.round_end_at = time.time()
        state.deadline = None
    state.bump()


def guess(state: GameState, actor_id: str, word: str) -> dict[str, Any]:
    if state.phase != Phase.guessing:
        raise GameError("Зараз не фаза відгадування", "invalid_phase")
    current = state.current_agent()
    if current is None or current.id != actor_id:
        raise GameError("Зараз інший гравець має відповідати", "not_your_turn")

    index = _find_card_index(state, word)
    if index is None:
        raise GameError(f"Слова «{word}» немає на полі", "unknown_word")
    if index in state.revealed:
        raise GameError(
            f"Карта «{state.board[index].word}» уже відкрита", "already_revealed")

    card = state.board[index]
    team = state.active_team
    state.revealed[index] = card.color
    state.revealed_by[index] = team
    state.turn_guesses.append(card.word)
    state.agent_cursor[team] += 1
    result: dict[str, Any] = {"index": index,
                              "word": card.word, "color": card.color}

    if card.color == POLICE:
        state.emit(
            "police_hit",
            f"⚠️ {current.name} відкрив ПОЛІЦЕЙСЬКОГО «{card.word}» — "
            f"{TEAM_LABELS[team]} програли раунд",
            team=team,
            actor=actor_id,
        )
        _finish_round(state, OTHER_TEAM[team], "поліцейський")
        return result

    if card.color == team:
        state.emit(
            "correct_guess",
            f"✓ {current.name}: «{card.word}» — карта {TEAM_LABELS[team]}",
            team=team,
            actor=actor_id,
        )
        if state.remaining_cards(team) == 0:
            _finish_round(state, team, "усі карти відкриті")
            return result
        state.guesses_left -= 1
        if state.guesses_left <= 0:
            state.emit("guesses_exhausted",
                       "Спроби вичерпано — передача ходу", team=team)
            switch_turn(state)
        else:
            refresh_deadline(state)
            state.bump()
        return result

    state.emit(
        "wrong_guess",
        f"✗ {current.name}: «{card.word}» — не ваша карта — передача ходу",
        team=team,
        actor=actor_id,
    )
    switch_turn(state)
    return result


def pass_turn(state: GameState, actor_id: str) -> None:
    if state.phase != Phase.guessing:
        raise GameError(
            "Передати хід можна лише під час відгадування", "invalid_phase")
    current = state.current_agent()
    master = state.master_of(state.active_team)
    if actor_id not in {current.id if current else None, master.id if master else None}:
        raise GameError(
            "Передати хід може поточний гравець або майстер активної команди", "forbidden")
    participant = state.get_participant(actor_id)
    state.emit(
        "turn_passed",
        f"{participant.name if participant else 'Учасник'} передав хід",
        team=state.active_team,
        actor=actor_id,
    )
    switch_turn(state)


def next_round(state: GameState, actor_id: str) -> None:
    if actor_id != state.host_id:
        raise GameError("Наступний раунд запускає хост", "forbidden")
    if state.phase != Phase.round_end:
        raise GameError("Раунд ще не завершено", "invalid_phase")
    state.starting_team = OTHER_TEAM[state.starting_team]
    start_round(state)


def apply_timeout(state: GameState, now: float | None = None) -> bool:
    """Return True if a human player's timer expired and the turn was switched."""
    now = now if now is not None else time.time()
    if state.phase not in (Phase.clue, Phase.guessing):
        return False
    if state.deadline is None or now < state.deadline:
        return False
    state.deadline = None
    state.deadline_key = None
    state.emit("timeout", "Час вийшов — хід передано іншій команді",
               team=state.active_team)
    switch_turn(state, now)
    return True


def maybe_auto_next_round(state: GameState, now: float | None = None, delay: float = 10.0) -> bool:
    if state.phase != Phase.round_end or state.round_end_at is None:
        return False
    now = now if now is not None else time.time()
    if now - state.round_end_at < delay:
        return False
    state.starting_team = OTHER_TEAM[state.starting_team]
    start_round(state)
    return True
