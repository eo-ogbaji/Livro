"""
Normalized data structures shared across all ingestion sources.
All external API data is mapped to these structures before storage.
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional


@dataclass
class NormalizedTeam:
    external_id: int
    name: str
    short_name: Optional[str] = None
    country: Optional[str] = None
    logo_url: Optional[str] = None
    venue: Optional[str] = None


@dataclass
class NormalizedLeague:
    external_id: int
    name: str
    country: Optional[str] = None
    logo_url: Optional[str] = None
    season: Optional[int] = None


@dataclass
class NormalizedMatchStats:
    home_possession: Optional[float] = None
    away_possession: Optional[float] = None
    home_shots: int = 0
    away_shots: int = 0
    home_shots_on_target: int = 0
    away_shots_on_target: int = 0
    home_attacks: int = 0
    away_attacks: int = 0
    home_dangerous_attacks: int = 0
    away_dangerous_attacks: int = 0
    home_corners: int = 0
    away_corners: int = 0
    home_fouls: int = 0
    away_fouls: int = 0
    home_yellow_cards: int = 0
    away_yellow_cards: int = 0
    home_red_cards: int = 0
    away_red_cards: int = 0
    home_xg: Optional[float] = None
    away_xg: Optional[float] = None
    home_passes: int = 0
    away_passes: int = 0
    home_pass_accuracy: Optional[float] = None
    away_pass_accuracy: Optional[float] = None
    home_offsides: int = 0
    away_offsides: int = 0


@dataclass
class NormalizedMatchEvent:
    external_id: Optional[int]
    minute: int
    extra_minute: Optional[int]
    event_type: str  # goal, card, subst, var
    team_id: int
    player_name: Optional[str]
    player_assist: Optional[str]
    detail: Optional[str]
    comments: Optional[str] = None


@dataclass
class NormalizedMatch:
    external_id: int
    home_team: NormalizedTeam
    away_team: NormalizedTeam
    league: NormalizedLeague
    scheduled_at: datetime
    status: str  # maps to MatchStatus enum
    minute: int = 0
    home_score: int = 0
    away_score: int = 0
    venue: Optional[str] = None
    referee: Optional[str] = None
    season: Optional[int] = None
    round: Optional[str] = None
    raw_status: Optional[str] = None
    stats: Optional[NormalizedMatchStats] = None
    events: List[NormalizedMatchEvent] = field(default_factory=list)


@dataclass
class NormalizedOdds:
    match_external_id: int
    bookmaker: str
    home_win: Optional[float] = None
    draw: Optional[float] = None
    away_win: Optional[float] = None
    over_25: Optional[float] = None
    under_25: Optional[float] = None
    over_35: Optional[float] = None
    under_35: Optional[float] = None
    btts_yes: Optional[float] = None
    btts_no: Optional[float] = None
    asian_handicap_home: Optional[float] = None
    asian_handicap_away: Optional[float] = None
    asian_handicap_line: Optional[float] = None


# ─── Status mapping ───────────────────────────────────────────────────────────

API_FOOTBALL_STATUS_MAP: Dict[str, str] = {
    "NS": "scheduled",
    "1H": "live",
    "2H": "live",
    "ET": "live",
    "P": "live",
    "HT": "halftime",
    "FT": "finished",
    "AET": "finished",
    "PEN": "finished",
    "BT": "live",
    "SUSP": "postponed",
    "INT": "postponed",
    "PST": "postponed",
    "CANC": "cancelled",
    "ABD": "cancelled",
    "AWD": "finished",
    "WO": "finished",
    "LIVE": "live",
}
