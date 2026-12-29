import type { GameView, Role, Team, TimerOption } from './types';

export class ApiError extends Error {
  code: string;
  constructor(code: string, message: string) {
    super(message);
    this.code = code;
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(path, {
    credentials: 'include',
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data.detail || {};
    throw new ApiError(detail.code || `http_${res.status}`, detail.message || res.statusText);
  }
  return data as T;
}

export const api = {
  createRoom(name: string, team: Team = 'red', role: Role = 'master') {
    return request<{ state: GameView }>('/api/rooms', {
      method: 'POST',
      body: JSON.stringify({ name, team, role }),
    });
  },
  joinRoom(code: string, name: string, team?: Team, role: Role = 'agent') {
    return request<{ state: GameView }>(`/api/rooms/${code}/join`, {
      method: 'POST',
      body: JSON.stringify({ name, team, role }),
    });
  },
  getState(code: string) {
    return request<{ state: GameView }>(`/api/rooms/${code}/state`);
  },
  action(code: string, payload: Record<string, unknown>) {
    return request<{ state: GameView }>(`/api/rooms/${code}/action`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },
};

export const TIMER_OPTIONS: TimerOption[] = [0, 60, 180, 300, 600];
