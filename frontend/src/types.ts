export type Team = 'red' | 'blue';
export type Role = 'master' | 'agent';
export type Phase = 'lobby' | 'clue' | 'guessing' | 'round_end' | 'match_end';
export type TimerOption = 0 | 60 | 180 | 300 | 600;

export interface GameConfig {
  team_size: number;
  wins_to_win: number;
  timer_seconds: TimerOption;
}

export interface ParticipantView {
  id: string;
  name: string;
  team: Team;
  role: Role;
  is_ai: boolean;
  is_host: boolean;
  is_current_actor: boolean;
}

export interface BoardCell {
  index: number;
  word: string;
  revealed_color: string | null;
  revealed_by: Team | null;
  color?: string; // ONLY present in the master's projection
}

export interface GameEvent {
  seq: number;
  at: number;
  kind: string;
  team: Team | null;
  actor: string | null;
  text: string;
}

export interface GameView {
  code: string;
  version: number;
  phase: Phase;
  config: GameConfig;
  participants: ParticipantView[];
  me: ParticipantView | null;
  is_master_view: boolean;
  board: BoardCell[];
  active_team: Team;
  active_team_label: string;
  starting_team: Team;
  round_number: number;
  match_score: Record<Team, number>;
  round_winner: Team | null;
  match_winner: Team | null;
  round_end_at: number | null;
  clue: { word: string; number: number; by: string | null } | null;
  guesses_left: number;
  turn_guesses: string[];
  current_actor: {
    id: string;
    name: string;
    team: Team;
    role: Role;
    is_ai: boolean;
  } | null;
  deadline: number | null;
  now: number;
  events: GameEvent[];
  can: {
    set_config: boolean;
    start_match: boolean;
    add_ai: boolean;
    next_round: boolean;
    give_clue: boolean;
    guess: boolean;
    pass_turn: boolean;
  };
}
