import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from './api';
import type { GameView } from './types';

export function useGameSocket(code: string, initialState: GameView | null) {
  const [state, setState] = useState<GameView | null>(initialState);
  const [error, setError] = useState<string | null>(null);
  const [connected, setConnected] = useState(false);
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    let disposed = false;
    let attempt = 0;
    let reconnectTimer: number | undefined;

    const connect = () => {
      if (disposed) return;
      const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const ws = new WebSocket(`${proto}//${window.location.host}/ws/rooms/${code}`);
      wsRef.current = ws;

      ws.onopen = () => {
        attempt = 0;
        setConnected(true);
      };
      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);
          if (msg.type === 'state') {
            setState(msg.state as GameView);
            setError(null);
          } else if (msg.type === 'error') {
            setError(msg.message || 'Помилка');
          }
        } catch {
          setError('Не вдалося розібрати повідомлення сервера');
        }
      };
      ws.onclose = () => {
        setConnected(false);
        if (disposed) return;
        attempt += 1;
        reconnectTimer = window.setTimeout(connect, Math.min(1000 * attempt, 5000));
      };
      ws.onerror = () => setConnected(false);
    };

    connect();
    return () => {
      disposed = true;
      window.clearTimeout(reconnectTimer);
      wsRef.current?.close();
    };
  }, [code]);

  const send = useCallback(
    async (payload: Record<string, unknown>) => {
      const ws = wsRef.current;
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify(payload));
        return;
      }
      try {
        const res = await api.action(code, payload);
        setState(res.state);
        setError(null);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Помилка дії');
      }
    },
    [code],
  );

  return { state, setState, error, setError, connected, send };
}
