// ─── Core domain types ────────────────────────────────────────────────────────

export type MatchStatus = "scheduled" | "live" | "halftime" | "finished" | "postponed" | "cancelled";
export type AlertSeverity = "low" | "medium" | "high" | "critical";
export type AlertType =
  | "HIGH_MOMENTUM_SWING"
  | "POSSIBLE_NEXT_GOAL"
  | "OVER_VALUE_DETECTED"
  | "DEFENSIVE_COLLAPSE"
  | "COMEBACK_POTENTIAL"
  | "ODDS_DRIFT"
  | "FAKE_PRESSURE";

export interface MatchSummary {
  id: string;
  external_id: number;
  home_team: string;
  away_team: string;
  home_team_logo: string | null;
  away_team_logo: string | null;
  home_score: number;
  away_score: number;
  minute: number;
  status: MatchStatus;
  league_name: string | null;
  home_momentum: number | null;
  away_momentum: number | null;
  momentum_delta: number | null;
  home_goal_5min: number | null;
  away_goal_5min: number | null;
  confidence: number | null;
}

export interface MomentumData {
  home: number;
  away: number;
  delta: number;
  velocity: number;
  home_attack_intensity: number;
  away_attack_intensity: number;
  home_defensive_instability: number;
  away_defensive_instability: number;
  home_pressure_persistence: number;
  away_pressure_persistence: number;
  is_fake_pressure_home: boolean;
  is_fake_pressure_away: boolean;
  tactical_collapse: boolean;
  comeback_pattern: boolean;
  signals: string[];
}

export interface PredictionData {
  home_goal_5min: number;
  away_goal_5min: number;
  home_goal_15min: number;
  away_goal_15min: number;
  home_win: number;
  draw: number;
  away_win: number;
  over_25: number;
  under_25: number;
  over_35: number;
  under_35: number;
  btts: number;
  home_comeback: number;
  away_comeback: number;
  no_more_goals: number;
  confidence: number;
  generated_at?: string;
}

export interface LiveStats {
  minute: number;
  home_possession: number | null;
  away_possession: number | null;
  home_shots: number;
  away_shots: number;
  home_shots_on_target: number;
  away_shots_on_target: number;
  home_attacks: number;
  away_attacks: number;
  home_dangerous_attacks: number;
  away_dangerous_attacks: number;
  home_corners: number;
  away_corners: number;
  home_xg: number | null;
  away_xg: number | null;
  home_red_cards: number;
  away_red_cards: number;
  home_yellow_cards: number;
  away_yellow_cards: number;
  captured_at: string | null;
}

export interface MatchDetail {
  id: string;
  external_id: number;
  home_team: string;
  away_team: string;
  home_team_logo: string | null;
  away_team_logo: string | null;
  home_score: number;
  away_score: number;
  minute: number;
  status: MatchStatus;
  league_name: string | null;
  venue: string | null;
  referee: string | null;
  latest_stats: LiveStats | null;
  latest_momentum: MomentumHistoryPoint | null;
  latest_prediction: PredictionData | null;
  ai_explanation: string | null;
  ai_signals: string[] | null;
}

export interface MomentumHistoryPoint {
  minute: number;
  home_momentum: number;
  away_momentum: number;
  momentum_delta: number;
  momentum_velocity: number;
  home_attack_intensity: number;
  away_attack_intensity: number;
  home_defensive_instability: number;
  away_defensive_instability: number;
  is_fake_pressure_home: boolean;
  is_fake_pressure_away: boolean;
  tactical_collapse: boolean;
  comeback_pattern: boolean;
  calculated_at: string | null;
}

export interface Alert {
  id: string;
  match_id: string;
  minute: number | null;
  alert_type: AlertType;
  severity: AlertSeverity;
  title: string;
  message: string;
  confidence: number | null;
  supporting_stats: Record<string, unknown> | null;
  is_read: boolean;
  created_at: string | null;
}

// ─── WebSocket message types ──────────────────────────────────────────────────

export interface WsMatchUpdate {
  type: "match_update";
  match_id: string;
  external_id: number;
  home_team: string;
  away_team: string;
  home_score: number;
  away_score: number;
  minute: number;
  status: MatchStatus;
  home_logo: string | null;
  away_logo: string | null;
  league_name: string;
  momentum: MomentumData;
  predictions: PredictionData;
  ai_explanation: string;
  timestamp: string;
}

export interface WsAlert {
  type: "alert";
  id: string;
  match_id: string;
  match_label: string;
  minute: number;
  alert_type: AlertType;
  severity: AlertSeverity;
  title: string;
  message: string;
  confidence: number;
  supporting_stats: Record<string, unknown>;
  timestamp: string;
}

export type WsMessage = WsMatchUpdate | WsAlert | { type: "pong" };

// ─── Admin types ──────────────────────────────────────────────────────────────

export interface SystemHealth {
  status: string;
  database: string;
  redis: string;
  ws_connections: number;
  ws_active_matches: number;
}

export interface SystemStats {
  live_matches: number;
  total_matches: number;
  total_alerts: number;
  total_predictions: number;
  total_snapshots: number;
  redis_memory_used_mb: number;
  ws_total_connections: number;
}
