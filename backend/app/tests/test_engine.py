"""Unit tests for the authoritative game rules and role-based visibility."""

from __future__ import annotations

import pytest
from app.engine import (
    GameError,
    add_ai,
    apply_timeout,
    create_game,
    fill_ai,
    give_clue,
    guess,
    join_game,
    next_round,
    pass_turn,
    start_match,
    update_config,
)
from app.models import BLUE, RED, TIMER_OPTIONS, Clue, GameConfig, Phase, Role
from app.projection import project_state
from pydantic import ValidationError


def _ready_game(team_size: int = 3, wins_to_win: int = 1, timer_seconds: int = 0):
    state = create_game("ABC123", "Хост", RED, Role.master)
    state.config = GameConfig(
        team_size=team_size, wins_to_win=wins_to_win, timer_seconds=timer_seconds  # type: ignore[arg-type]
    )
    fill_ai(state)
    start_match(state, state.host_id)
    return state


def _clue_for(state) -> Clue:
    team = state.active_team
    word = next(
        card.word
        for idx, card in enumerate(state.board)
        if card.color == team and idx not in state.revealed
    )
    return Clue(clue_word="асоціація", number=1, target_cards=[word], explanation="тест")


def test_fill_ai_makes_teams_equal_with_one_master_each():
    state = create_game("ABC123", "Хост")
    fill_ai(state)
    for team in (RED, BLUE):
        members = state.team_participants(team)
        assert len(members) == 2
        assert len([p for p in members if p.role == Role.master]) == 1
        assert len([p for p in members if p.role == Role.agent]) == 1
        assert all(p.is_ai for p in members if p.id != state.host_id)


def test_two_humans_in_one_team_and_single_agent_guessing():
    state = create_game("ABC123", "Хост", RED, Role.master)
    second = join_game(state, "Другий", RED, Role.agent)
    assert second.role == Role.agent

    with pytest.raises(GameError, match="заповнена"):
        join_game(state, "Третій", RED, Role.agent)

    fill_ai(state)
    start_match(state, state.host_id)
    assert state.config.team_size == 2
    assert len(state.participants) == 4

    give_clue(state, state.master_of(RED).id, Clue(clue_word="асоціація", number=1))
    agent = state.current_agent()
    assert agent is not None and agent.id == second.id
    red_word = next(
        c.word for i, c in enumerate(state.board) if c.color == RED and i not in state.revealed
    )
    result = guess(state, agent.id, red_word)
    assert result["color"] == RED


def test_only_masters_receive_hidden_colors():
    state = _ready_game()
    host = state.get_participant(state.host_id)
    agent = state.agents_of(RED)[0]
    enemy = state.master_of(BLUE)

    master_view = project_state(state, host.id)
    agent_view = project_state(state, agent.id)
    enemy_view = project_state(state, enemy.id)

    assert master_view["is_master_view"] is True
    assert enemy_view["is_master_view"] is True
    assert all("color" in cell for cell in master_view["board"])
    assert all("color" in cell for cell in enemy_view["board"])
    assert agent_view["is_master_view"] is False
    assert all("color" not in cell for cell in agent_view["board"])
    assert all(cell["revealed_color"] is None for cell in agent_view["board"])


def test_clue_validation_and_plus_one_guesses():
    state = _ready_game()
    master = state.master_of(RED)
    team_word = next(c.word for c in state.board if c.color == RED)
    enemy_word = next(c.word for c in state.board if c.color == BLUE)

    with pytest.raises(GameError, match="збігається"):
        give_clue(state, master.id, Clue(clue_word=team_word, number=1))
    with pytest.raises(GameError, match="не карта команди"):
        give_clue(state, master.id, Clue(clue_word="асоціація", number=1, target_cards=[enemy_word]))
    with pytest.raises(GameError, match="одним словом"):
        give_clue(state, master.id, Clue(clue_word="два слова", number=1))

    give_clue(state, master.id, Clue(clue_word="асоціація", number=2))
    assert state.phase == Phase.guessing
    assert state.guesses_left == 3  # number + 1

    # Give a clue with number equal to all remaining cards — still number+1 attempts.
    state2 = _ready_game()
    m2 = state2.master_of(RED)
    give_clue(state2, m2.id, Clue(clue_word="асоціація", number=8))
    assert state2.guesses_left == 9


def test_correct_guess_rotates_agents_and_consumes_attempt():
    state = _ready_game()
    state.active_team = RED
    state.phase = Phase.clue
    give_clue(state, state.master_of(RED).id, Clue(clue_word="асоціація", number=3))
    first_agent = state.current_agent()
    red_word = next(
        c.word for i, c in enumerate(state.board) if c.color == RED and i not in state.revealed
    )
    result = guess(state, first_agent.id, red_word)
    assert result["color"] == RED
    assert state.guesses_left == 3
    assert state.current_agent().id != first_agent.id
    assert project_state(state, first_agent.id)["board"][result["index"]]["revealed_color"] == RED


def test_wrong_guess_switches_turn():
    state = _ready_game()
    give_clue(state, state.master_of(RED).id, Clue(clue_word="асоціація", number=2))
    agent = state.current_agent()
    grey_word = next(c.word for c in state.board if c.color == "grey")
    guess(state, agent.id, grey_word)
    assert state.active_team == BLUE
    assert state.phase == Phase.clue


def test_police_card_is_instant_round_loss():
    state = _ready_game()
    give_clue(state, state.master_of(RED).id, Clue(clue_word="асоціація", number=2))
    agent = state.current_agent()
    police_word = next(c.word for c in state.board if c.color == "police")
    guess(state, agent.id, police_word)
    assert state.phase == Phase.match_end
    assert state.match_winner == BLUE
    assert state.match_score == {RED: 0, BLUE: 1}


def test_pass_turn_by_agent_and_master():
    state = _ready_game()
    give_clue(state, state.master_of(RED).id, Clue(clue_word="асоціація", number=2))
    pass_turn(state, state.current_agent().id)
    assert state.active_team == BLUE

    give_clue(state, state.master_of(BLUE).id, Clue(clue_word="асоціація", number=2))
    pass_turn(state, state.master_of(BLUE).id)
    assert state.active_team == RED


def test_timer_options_are_minutes():
    assert TIMER_OPTIONS == (0, 60, 180, 300, 600)
    with pytest.raises(ValidationError):
        GameConfig(timer_seconds=5)
    state = create_game("ABC123", "Хост")
    update_config(state, state.host_id, GameConfig(timer_seconds=180))
    assert "таймер 3 хв" in state.events[-1].text


def test_timer_timeout_switches_turn():
    state = _ready_game(timer_seconds=60)
    assert state.deadline is not None
    assert apply_timeout(state, state.deadline + 1) is True
    assert state.active_team == BLUE
    assert state.phase == Phase.clue


def test_best_of_three_and_next_round():
    state = _ready_game(wins_to_win=3)
    give_clue(state, state.master_of(RED).id, Clue(clue_word="асоціація", number=2))
    police_word = next(c.word for c in state.board if c.color == "police")
    guess(state, state.current_agent().id, police_word)

    assert state.phase == Phase.round_end
    assert state.match_score[BLUE] == 1
    assert state.match_winner is None
    next_round(state, state.host_id)
    assert state.phase == Phase.clue
    assert state.round_number == 2
    assert state.starting_team == BLUE
    assert state.active_team == BLUE


def test_host_config_changes_and_ai_trim():
    state = create_game("ABC123", "Хост")
    add_ai(state)
    update_config(state, state.host_id, GameConfig(team_size=4, wins_to_win=2, timer_seconds=300))
    assert state.config.team_size == 4
    assert state.config.timer_seconds == 300
    update_config(state, state.host_id, GameConfig(team_size=2))
    assert state.config.team_size == 2
    assert all(len(state.team_participants(t)) <= 2 for t in (RED, BLUE))
