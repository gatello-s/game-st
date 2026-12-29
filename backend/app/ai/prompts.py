"""Different prompts for the AI spymaster (sees colours) and AI field agent (does not)."""

from __future__ import annotations

from typing import Any

from ..engine import validate_clue
from ..models import TEAM_LABELS, TEAM_SIZES, Clue, GameState, Participant
from ..projection import project_state

JSON_MASTER_INSTRUCTIONS_old = (
    "\n\nВідповідай ТІЛЬКИ валідним JSON-об'єктом (без markdown, без тексту до/після):\n"
    '{"clue_word": "одне слово українською", "number": 2, '
    '"target_cards": ["точне слово з поля"], "explanation": "коротке пояснення"}\n'
)

JSON_MASTER_INSTRUCTIONS = (
    "\n\nВідповідай ТІЛЬКИ валідним JSON без ``` і без зайвого тексту:\n"
    '{"clue_word": "слово", "number": 2, "target_cards": ["точне слово з поля"], '
    '"explanation": "коротко до 10 слів"}'
)

JSON_PLAYER_INSTRUCTIONS = (
    "\n\nВідповідай ТІЛЬКИ валідним JSON-об'єктом (без markdown, без тексту до/після):\n"
    '{"word": "точне слово з поля"}\n'
    "або, якщо не можеш впевнено вибрати слово: {\"pass\": true}\n"
)


def _board_for_master(state: GameState) -> str:
    lines: list[str] = []
    for row in range(5):
        cells = [
            f"{card.word} ({card.color})"
            for card in state.board[row * 5: (row + 1) * 5]
        ]
        lines.append(f"  {row + 1}) " + ", ".join(cells))
    return "\n".join(lines)


def build_master_prompt_old(state: GameState) -> str:
    team = state.active_team
    remaining = [
        card.word
        for idx, card in enumerate(state.board)
        if card.color == team and idx not in state.revealed
    ]
    all_words = ", ".join(card.word for card in state.board)
    return (
        "Ти — спаймастер у грі «Гострі язики». Ти бачиш усе поле з кольорами.\n"
        "Позначення: red — червоні, blue — сині, police — поліцейський "
        "(якщо команда його відкриє — миттєва поразка), grey — нейтральні.\n\n"
        f"Поле 5×5:\n{_board_for_master(state)}\n\n"
        f"Активна команда — {TEAM_LABELS[team]}. Її НЕВІДКРИТІ карти:\n  {', '.join(remaining)}\n\n"
        "Дай РІВНО ОДНУ підказку для своєї команди:\n"
        f"- clue_word: одне слово українською, якого НЕМАЄ серед 25 слів ({all_words}).\n"
        f"- number: від 1 до {len(remaining)} — скільки карт твоєї команди пов'язані з підказкою.\n"
        "- target_cards: рівно `number` слів ІЗ СПИСКУ ТВОЇХ НЕВІДКРИТИХ КАРТ. "
        "Не бери карти суперника, сірі, поліцейського чи вже відкриті.\n"
        "- explanation: коротко поясни зв'язок.\n"
        "Гравці вашої команди мають зробити number + 1 спроб, тому обирай безпечну "
        "підказку: уникай асоціацій із картами суперника, сірими та поліцейським.\n"
    )


def build_master_prompt(state: GameState) -> str:
    team = state.active_team
    enemy_team = "blue" if team == "red" else "red"

    my_words: list[str] = []
    enemy_words: list[str] = []
    police_words: list[str] = []
    grey_words: list[str] = []
    revealed_words: list[str] = []

    for idx, card in enumerate(state.board):
        if idx in state.revealed:
            revealed_words.append(card.word)
            continue
        if card.color == team:
            my_words.append(card.word)
        elif card.color == enemy_team:
            enemy_words.append(card.word)
        elif card.color == "police":
            police_words.append(card.word)
        else:
            grey_words.append(card.word)

    max_num = max(1, min(3, len(my_words)))
    revealed_line = ", ".join(revealed_words) if revealed_words else "немає"

    return (
        "Ти — спаймастер у грі «Гострі язики». Дай ОДНУ безпечну підказку.\n\n"
        f"ТВОЯ КОМАНДА: {TEAM_LABELS[team]} ({team})\n"
        f"СВОЇ НЕВІДКРИТІ (заборонено як clue_word, можна в target_cards): {', '.join(my_words)}\n"
        f"СУПЕРНИК (не чіпати): {', '.join(enemy_words)}\n"
        f"ПОЛІЦЕЙСЬКИЙ — миттєва поразка: {', '.join(police_words)}\n"
        f"СІРІ (бажано уникати): {', '.join(grey_words)}\n"
        f"ВЖЕ ВІДКРИТІ (заборонено як clue_word): {revealed_line}\n\n"
        "КРОКИ:\n"
        f"1. Обери 1–{len(my_words)} слова зі «СВОЇ НЕВІДКРИТІ» зі спільним змістом.\n"
        "2. Придумай ОДНЕ слово українською (clue_word), якого НЕМАЄ серед усіх слів поля "
        "(ні невідкритих, ні у ВЖЕ ВІДКРИТІ) і яке не є спільнокореневим до них.\n"
        f"3. У target_cards скопіюй обрані слова літера в літеру. number = len(target_cards) (1..{max_num}).\n"
    )


def build_master_feedback(state: GameState, clue: Clue, problems: list[str]) -> str:
    team = state.active_team
    remaining = [
        card.word
        for idx, card in enumerate(state.board)
        if card.color == team and idx not in state.revealed
    ]
    return (
        "\n\nПопередня підказка порушила правила:\n"
        + "\n".join(f"- {p}" for p in problems)
        + f"\nДозволені карти: {', '.join(remaining)}.\n"
        "Дай виправлену відповідь у тому ж JSON-форматі."
    )


def build_player_prompt(state: GameState, actor: Participant) -> str:
    """Build a prompt using ONLY the public projection available to this agent."""
    view: dict[str, Any] = project_state(state, actor.id)
    visible_lines: list[str] = []
    for row in range(5):
        cells = []
        for cell in view["board"][row * 5: (row + 1) * 5]:
            color = cell["revealed_color"]
            label = {"red": "ЧЕРВОНА", "blue": "СИНЯ", "police": "ПОЛІЦЕЙСЬКИЙ", "grey": "СІРА"}.get(
                color or "", "?"
            )
            cells.append(
                f"{cell['word']} [{label if color else 'не відкрита'}]")
        visible_lines.append(f"  {row + 1}) " + ", ".join(cells))

    team = actor.team
    revealed_own = sum(
        1
        for idx, color in state.revealed.items()
        if state.board[idx].color == team and color == team
    )
    remaining_own = max(0, TEAM_SIZES[team] - revealed_own)
    clue = view["clue"] or {}
    already_tried = ", ".join(view["turn_guesses"]) or "—"
    clue_word = clue.get("word", "—")
    clue_number = clue.get("number", 0)

    return (
        "Ти — польовий гравець у грі «Гострі язики». Ти НЕ бачиш кольори невідкритих карт.\n"
        f"Твоя команда — {TEAM_LABELS[team]}. Твій майстер дав підказку:\n"
        f"  СЛОВО: «{clue_word}»  |  ЧИСЛО: {clue_number}  |  "
        f"ЗАЛИШИЛОСЬ СПРОБ: {view['guesses_left']}\n"
        "Це означає, що підказка пов'язана з кількома картами саме вашої команди, "
        "але невідомо, які саме. Мета — назвати слово, що найімовірніше є вашою картою.\n\n"
        "Поле (тільки відкриті карти мають відомий колір):\n"
        + "\n".join(visible_lines)
        + f"\n\nУже названі слова в цьому ході: {already_tried}\n"
        f"Скільки карт вашої команди ще не відкрито: {remaining_own}\n"
        "Якщо відкриєш не свою карту (сіру, суперника або поліцейського) — хід одразу "
        "перейде до суперника, а поліцейський означає миттєву поразку.\n"
        "Оберни ОДНЕ невідкрите слово з поля, найбільш пов'язане з підказкою, "
        "або передай хід ({\"pass\": true}), якщо жоден варіант не видається безпечним.\n"
    )


def validate_player_action(state: GameState, payload: dict[str, Any]) -> tuple[str | None, str | None]:
    """Return (word_or_none_for_pass, error_message)."""
    if payload.get("pass") is True:
        return None, None
    word = str(payload.get("word", "")).strip()
    if not word:
        return None, "немає поля 'word' і не обрано pass"
    index = next((i for i, card in enumerate(state.board)
                 if card.word.lower() == word.lower()), None)
    if index is None:
        return None, f"слова «{word}» немає на полі"
    if index in state.revealed:
        return None, f"карта «{state.board[index].word}» уже відкрита"
    return state.board[index].word, None


def clue_problems_text(clue: Clue, state: GameState) -> list[str]:
    return validate_clue(clue, state)
