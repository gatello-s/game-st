import { useEffect, useState } from 'react';
import type { GameView } from '../types';

interface Props {
  state: GameView;
  onSend: (payload: Record<string, unknown>) => void;
}

function formatTime(totalSeconds: number): string {
  return `${Math.floor(totalSeconds / 60)}:${String(totalSeconds % 60).padStart(2, '0')}`;
}

export function CluePanel({ state, onSend }: Props) {
  const [clueWord, setClueWord] = useState('');
  const [clueNumber, setClueNumber] = useState(1);
  const [clockOffset, setClockOffset] = useState(0);
  const [secondsLeft, setSecondsLeft] = useState<number | null>(null);

  useEffect(() => {
    setClockOffset(state.now - Date.now() / 1000);
  }, [state.now, state.version]);

  useEffect(() => {
    if (!state.deadline) {
      setSecondsLeft(null);
      return;
    }
    const update = () => {
      const remaining = state.deadline! - (Date.now() / 1000 + clockOffset);
      setSecondsLeft(Math.max(0, Math.ceil(remaining)));
    };
    update();
    const id = window.setInterval(update, 250);
    return () => window.clearInterval(id);
  }, [state.deadline, state.version, clockOffset]);

  const actor = state.current_actor;
  const isAiTurn = actor?.is_ai ?? false;

  const submitClue = (e: React.FormEvent) => {
    e.preventDefault();
    if (!clueWord.trim()) return;
    onSend({ type: 'give_clue', clue_word: clueWord.trim(), number: clueNumber });
    setClueWord('');
    setClueNumber(1);
  };

  return (
    <div className="panel clue-panel">
      <div className="turn-line">
        <span className={`team-pill team-${state.active_team}`}>{state.active_team_label}</span>
        <span className="phase-label">
          {state.phase === 'clue' && (isAiTurn ? 'ШІ-майстер дає підказку…' : 'Майстер дає підказку')}
          {state.phase === 'guessing' && (isAiTurn ? 'ШІ-гравець думає…' : 'Гравці відгадують')}
        </span>
        {secondsLeft !== null && (
          <span className={`timer ${secondsLeft <= 5 ? 'urgent' : ''}`}>
            ⏱ {formatTime(secondsLeft)}
          </span>
        )}
      </div>

      {state.clue && (
        <div className="current-clue">
          <div>
            <span className="clue-caption">Підказка</span>
            <strong>«{state.clue.word}»</strong>
          </div>
          <div className="clue-number">{state.clue.number}</div>
          <div>
            <span className="clue-caption">Залишилось спроб</span>
            <strong>{state.guesses_left}</strong>
          </div>
        </div>
      )}

      {state.phase === 'guessing' && state.turn_guesses.length > 0 && (
        <p className="tried">У цьому ході вже названо: {state.turn_guesses.join(', ')}</p>
      )}

      {state.can.give_clue && (
        <form className="clue-form" onSubmit={submitClue}>
          <h4>Ваша підказка як майстра</h4>
          <div className="row">
            <input
              value={clueWord}
              onChange={(e) => setClueWord(e.target.value)}
              placeholder="Одне слово українською"
              maxLength={40}
              required
            />
            <input
              type="number"
              min={1}
              max={8}
              value={clueNumber}
              onChange={(e) => setClueNumber(Number(e.target.value))}
              required
            />
            <button type="submit" className="primary">
              Дати підказку (буде number + 1 спроб)
            </button>
          </div>
          <small>Слово не має збігатися з жодним словом на полі.</small>
        </form>
      )}

      {state.can.pass_turn && (
        <button type="button" className="secondary" onClick={() => onSend({ type: 'pass_turn' })}>
          Передати хід іншій команді
        </button>
      )}
    </div>
  );
}
