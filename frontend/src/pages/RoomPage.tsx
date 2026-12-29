import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ApiError, api } from '../api';
import { BoardGrid } from '../components/BoardGrid';
import { CluePanel } from '../components/CluePanel';
import { EventLog } from '../components/EventLog';
import { Lobby } from '../components/Lobby';
import { PlayerList } from '../components/PlayerList';
import { RoundBanner } from '../components/RoundBanner';
import { SiteHeader } from '../components/SiteHeader';
import { useGameSocket } from '../useGameSocket';
import { loadProfile, saveProfile } from '../profile';
import type { PlayerProfile } from '../profile';
import type { GameView, Role, Team } from '../types';

export function RoomPage() {
  const { code = '' } = useParams();
  const [initial, setInitial] = useState<GameView | null>(null);
  const [loading, setLoading] = useState(true);
  const [needJoin, setNeedJoin] = useState(false);
  const [profile, setProfile] = useState<PlayerProfile>(() => loadProfile() ?? {
    name: '',
    team: 'red',
    role: 'agent',
  });
  const [joinError, setJoinError] = useState<string | null>(null);
  const { state, setState, error, connected, send } = useGameSocket(code, initial);

  useEffect(() => {
    let active = true;
    api
      .getState(code)
      .then((res) => {
        if (active) {
          setInitial(res.state);
          setState(res.state);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (!active) return;
        if (err instanceof ApiError && err.code === 'unauthorized') setNeedJoin(true);
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [code]);

  const update = (patch: Partial<PlayerProfile>) => {
    setProfile((prev) => saveProfile({ ...prev, ...patch }));
  };

  const join = async (e: React.FormEvent) => {
    e.preventDefault();
    setJoinError(null);
    try {
      const usedName = profile.name.trim() || 'Гравець';
      const { state: joined } = await api.joinRoom(code, usedName, profile.team, profile.role);
      if (joined.me) {
        saveProfile({ name: joined.me.name, team: joined.me.team, role: joined.me.role });
      } else {
        saveProfile({ name: usedName, team: profile.team, role: profile.role });
      }
      setNeedJoin(false);
      setInitial(joined);
      setState(joined);
    } catch (err) {
      setJoinError(err instanceof Error ? err.message : 'Не вдалося приєднатися');
    }
  };

  if (loading) {
    return (
      <div className="room">
        <SiteHeader />
        <p className="loading">Завантаження кімнати…</p>
      </div>
    );
  }

  if (needJoin && !state) {
    return (
      <div className="room">
        <SiteHeader />
        <form className="panel join-form" onSubmit={join}>
          <h2>Приєднання до кімнати {code}</h2>
          <label>
            Ваше ім'я
            <input
              value={profile.name}
              onChange={(e) => update({ name: e.target.value })}
              placeholder="Ім'я"
              maxLength={32}
              required
            />
          </label>
          <label>
            Команда
            <select value={profile.team} onChange={(e) => update({ team: e.target.value as Team })}>
              <option value="red">Червоні</option>
              <option value="blue">Сині</option>
            </select>
          </label>
          <label>
            Роль
            <select value={profile.role} onChange={(e) => update({ role: e.target.value as Role })}>
              <option value="agent">Гравець</option>
              <option value="master">Майстер</option>
            </select>
          </label>
          {joinError && <p className="error">{joinError}</p>}
          <button type="submit" className="primary big">
            Увійти
          </button>
        </form>
      </div>
    );
  }

  if (!state) {
    return (
      <div className="room">
        <SiteHeader />
        <div className="panel room-missing">
          <h2>Кімнату не знайдено</h2>
          <p className="muted">
            Можливо, кімнату закрили або минув термін її зберігання. Нік, команда й роль запам'ятані —
            можна одразу створити нову кімнату.
          </p>
          <Link to="/" className="primary big">
            На головну
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="room">
      <SiteHeader
        subtitle={`Кімната ${state.code} · Раунд ${state.round_number} · до ${state.config.wins_to_win} перемог`}
        right={
          <>
            <span className={`conn ${connected ? 'on' : 'off'}`}>
              {connected ? "● з'єднано" : '○ перепідключення…'}
            </span>
            {state.me && (
              <span className="identity">
                Ви: <strong>{state.me.name}</strong> ·{' '}
                {state.me.role === 'master' ? 'майстер' : 'гравець'} ·{' '}
                {state.me.team === 'red' ? 'червоні' : 'сині'}
              </span>
            )}
          </>
        }
      />

      {error && <p className="error">{error}</p>}

      {state.phase === 'lobby' ? (
        <Lobby state={state} onSend={send} />
      ) : (
        <div className="game-layout">
          <main className="main-column">
            <div className="panel score-strip">
              <div className={`score red team-${state.active_team === 'red' ? 'active' : ''}`}>
                ЧЕРВОНІ <strong>{state.match_score.red}</strong>
              </div>
              <div className="vs">:</div>
              <div className={`score blue team-${state.active_team === 'blue' ? 'active' : ''}`}>
                СИНІ <strong>{state.match_score.blue}</strong>
              </div>
            </div>
            <RoundBanner state={state} onSend={send} />
            <CluePanel state={state} onSend={send} />
            <div className="panel">
              <BoardGrid state={state} onGuess={(word) => send({ type: 'guess', word })} />
            </div>
          </main>
          <aside className="side-column">
            <div className="panel">
              <h3>Учасники</h3>
              <PlayerList state={state} />
            </div>
            <EventLog events={state.events} />
          </aside>
        </div>
      )}
    </div>
  );
}
