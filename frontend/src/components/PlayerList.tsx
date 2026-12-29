import type { GameView, Team } from '../types';

interface Props {
  state: GameView;
}

function TeamColumn({ state, team }: { state: GameView; team: Team }) {
  const members = state.participants.filter((p) => p.team === team);
  return (
    <div className={`team-column team-${team}`}>
      <h3>
        {team === 'red' ? 'ЧЕРВОНІ' : 'СИНІ'}
        <span className="score">{state.match_score[team]}</span>
      </h3>
      <ul>
        {members.map((p) => (
          <li key={p.id} className={p.is_current_actor ? 'active-actor' : ''}>
            <span className="who">
              {p.name}
              {p.is_ai && <em className="badge">ШІ</em>}
              {p.is_host && <em className="badge host">хост</em>}
            </span>
            <span className="role">{p.role === 'master' ? 'майстер' : 'гравець'}</span>
          </li>
        ))}
        {Array.from({ length: Math.max(0, state.config.team_size - members.length) }).map((_, i) => (
          <li key={`empty-${i}`} className="empty-slot">
            вільне місце
          </li>
        ))}
      </ul>
    </div>
  );
}

export function PlayerList({ state }: Props) {
  return (
    <div className="teams">
      <TeamColumn state={state} team="red" />
      <TeamColumn state={state} team="blue" />
    </div>
  );
}
