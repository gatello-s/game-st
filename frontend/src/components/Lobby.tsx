import { TIMER_OPTIONS } from '../api';
import type { GameConfig, GameView, Role, Team } from '../types';
import { PlayerList } from './PlayerList';

interface Props {
  state: GameView;
  onSend: (payload: Record<string, unknown>) => void;
}

export function Lobby({ state, onSend }: Props) {
  const update = (patch: Partial<GameConfig>) => {
    onSend({ type: 'set_config', config: { ...state.config, ...patch } });
  };

  return (
    <div className="panel lobby">
      <div className="room-code">
        Код кімнати: <strong>{state.code}</strong>
        <button
          type="button"
          className="tiny"
          onClick={() => navigator.clipboard?.writeText(state.code)}
        >
          Скопіювати
        </button>
      </div>

      <PlayerList state={state} />

      {state.can.set_config && (
        <div className="config-grid">
          <label>
            Гравців у команді (включно з майстром)
            <select
              value={state.config.team_size}
              onChange={(e) => update({ team_size: Number(e.target.value) })}
            >
              {[2, 3, 4, 5, 6, 7, 8].map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
          </label>
          <label>
            Перемог до фіналу
            <select
              value={state.config.wins_to_win}
              onChange={(e) => update({ wins_to_win: Number(e.target.value) })}
            >
              {[1, 2, 3, 4, 5].map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
          </label>
          <label>
            Таймер на хід
            <select
              value={state.config.timer_seconds}
              onChange={(e) => update({ timer_seconds: Number(e.target.value) as GameConfig['timer_seconds'] })}
            >
              {TIMER_OPTIONS.map((n) => (
                <option key={n} value={n}>
                  {n === 0 ? 'без таймера' : `${n / 60} хв`}
                </option>
              ))}
            </select>
          </label>
        </div>
      )}

      {state.can.add_ai && (
        <div className="row actions">
          <button type="button" className="secondary" onClick={() => onSend({ type: 'fill_ai' })}>
            Заповнити обидві команди ШІ
          </button>
          {(['red', 'blue'] as Team[]).map((team) =>
            (['master', 'agent'] as Role[]).map((role) => (
              <button
                key={`${team}-${role}`}
                type="button"
                className="tiny"
                onClick={() => onSend({ type: 'add_ai', team, role })}
              >
                + ШІ {team === 'red' ? 'червоні' : 'сині'} {role === 'master' ? 'майстер' : 'гравець'}
              </button>
            )),
          )}
        </div>
      )}

      {state.can.start_match ? (
        <button type="button" className="primary big" onClick={() => onSend({ type: 'start_match' })}>
          Почати матч
        </button>
      ) : (
        <p className="muted">Очікуємо хоста…</p>
      )}
    </div>
  );
}
