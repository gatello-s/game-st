import type { GameEvent } from '../types';

export function EventLog({ events }: { events: GameEvent[] }) {
  return (
    <div className="panel log-panel">
      <h3>Хід гри</h3>
      <ul className="event-list">
        {[...events].reverse().map((e) => (
          <li key={e.seq} className={`event kind-${e.kind}`}>
            <span className="event-time">
              {new Date(e.at * 1000).toLocaleTimeString('uk-UA', {
                hour: '2-digit',
                minute: '2-digit',
                second: '2-digit',
              })}
            </span>
            <span>{e.text}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
