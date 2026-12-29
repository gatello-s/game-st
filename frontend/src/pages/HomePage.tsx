import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api';
import { loadProfile, saveProfile } from '../profile';
import type { PlayerProfile } from '../profile';
import type { Role, Team } from '../types';

const HOST_DEFAULTS: PlayerProfile = { name: '', team: 'red', role: 'master' };

export function HomePage() {
  const navigate = useNavigate();
  const [profile, setProfile] = useState<PlayerProfile>(() => loadProfile() ?? HOST_DEFAULTS);
  const [joinCode, setJoinCode] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const update = (patch: Partial<PlayerProfile>) => {
    setProfile((prev) => saveProfile({ ...prev, ...patch }));
  };

  const create = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const usedName = profile.name.trim() || 'Хост';
      const { state } = await api.createRoom(usedName, profile.team, profile.role);
      if (state.me) {
        saveProfile({ name: state.me.name, team: state.me.team, role: state.me.role });
      } else {
        saveProfile({ name: usedName, team: profile.team, role: profile.role });
      }
      navigate(`/room/${state.code}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не вдалося створити кімнату');
    } finally {
      setBusy(false);
    }
  };

  const join = (e: React.FormEvent) => {
    e.preventDefault();
    const code = joinCode.trim().toUpperCase();
    if (code) navigate(`/room/${code}`);
  };

  return (
    <div className="home">
      <h1>Гострі язики</h1>
      <p className="subtitle">
        Дві команди по 3+ гравці (майстер + агенти), ШІ замість будь-кого, підказки з числом і
        брейкпоінтами в браузері.
      </p>

      <div className="home-grid">
        <form className="panel" onSubmit={create}>
          <h2>Створити кімнату</h2>
          <label>
            Ваше ім'я
            <input
              value={profile.name}
              onChange={(e) => update({ name: e.target.value })}
              placeholder="Хост"
              maxLength={32}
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
              <option value="master">Майстер (бачить кольори)</option>
              <option value="agent">Гравець (не бачить кольорів)</option>
            </select>
          </label>
          <button type="submit" className="primary big" disabled={busy}>
            Створити
          </button>
        </form>

        <form className="panel" onSubmit={join}>
          <h2>Приєднатися за кодом</h2>
          <label>
            Код кімнати
            <input
              value={joinCode}
              onChange={(e) => setJoinCode(e.target.value.toUpperCase())}
              placeholder="ABC123"
              maxLength={6}
              required
            />
          </label>
          <button type="submit" className="secondary big">
            Увійти
          </button>
        </form>
      </div>
      {error && <p className="error">{error}</p>}
    </div>
  );
}
