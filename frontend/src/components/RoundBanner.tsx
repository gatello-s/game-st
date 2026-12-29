import type { GameView } from '../types';

interface Props {
  state: GameView;
  onSend: (payload: Record<string, unknown>) => void;
}

export function RoundBanner({ state, onSend }: Props) {
  if (state.phase !== 'round_end' && state.phase !== 'match_end') return null;
  const winner = state.match_winner || state.round_winner;
  const isMatch = state.phase === 'match_end';
  return (
    <div className={`panel banner ${winner === 'red' ? 'banner-red' : 'banner-blue'}`}>
      <h2>
        {isMatch ? '🏆 Матч завершено' : 'Раунд завершено'}
      </h2>
      <p>
        Переможець: <strong>{winner === 'red' ? 'ЧЕРВОНІ' : 'СИНІ'}</strong> · Рахунок{' '}
        {state.match_score.red}:{state.match_score.blue}
      </p>
      {!isMatch && state.can.next_round && (
        <button type="button" className="primary" onClick={() => onSend({ type: 'next_round' })}>
          Наступний раунд (стартує {state.starting_team === 'red' ? 'синя' : 'червона'} команда)
        </button>
      )}
      {!isMatch && !state.can.next_round && <p className="muted">Наступний раунд почнеться автоматично…</p>}
    </div>
  );
}
