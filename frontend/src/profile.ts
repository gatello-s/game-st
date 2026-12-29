import type { Role, Team } from './types';

const STORAGE_KEY = 'gst_profile';

export interface PlayerProfile {
  name: string;
  team: Team;
  role: Role;
}

export const DEFAULT_PROFILE: PlayerProfile = { name: '', team: 'red', role: 'agent' };

function isTeam(value: unknown): value is Team {
  return value === 'red' || value === 'blue';
}

function isRole(value: unknown): value is Role {
  return value === 'master' || value === 'agent';
}

export function loadProfile(): PlayerProfile | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const data: unknown = JSON.parse(raw);
    if (typeof data !== 'object' || data === null) return null;
    const { name, team, role } = data as Record<string, unknown>;
    return {
      name: typeof name === 'string' ? name.slice(0, 32) : '',
      team: isTeam(team) ? team : DEFAULT_PROFILE.team,
      role: isRole(role) ? role : DEFAULT_PROFILE.role,
    };
  } catch {
    return null;
  }
}

export function saveProfile(patch: Partial<PlayerProfile>): PlayerProfile {
  const current = loadProfile() ?? DEFAULT_PROFILE;
  const next: PlayerProfile = {
    name: (patch.name ?? current.name).slice(0, 32),
    team: isTeam(patch.team) ? patch.team : current.team,
    role: isRole(patch.role) ? patch.role : current.role,
  };
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  } catch {
    // Приватний режим або заповнене сховище — просто не зберігаємо профіль.
  }
  return next;
}
