"""
SQLAlchemy ORM models for Livro Football Intelligence Platform.
All timestamps are stored in UTC.
"""
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from sqlalchemy import (
    BigInteger, Boolean, Column, DateTime, Float, ForeignKey,
    Index, Integer, String, Text, UniqueConstraint, JSON, Enum as SAEnum
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, relationship
import enum


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class MatchStatus(str, enum.Enum):
    SCHEDULED = "scheduled"
    LIVE = "live"
    HALFTIME = "halftime"
    FINISHED = "finished"
    POSTPONED = "postponed"
    CANCELLED = "cancelled"


class AlertType(str, enum.Enum):
    HIGH_MOMENTUM_SWING = "HIGH_MOMENTUM_SWING"
    POSSIBLE_NEXT_GOAL = "POSSIBLE_NEXT_GOAL"
    OVER_VALUE_DETECTED = "OVER_VALUE_DETECTED"
    DEFENSIVE_COLLAPSE = "DEFENSIVE_COLLAPSE"
    COMEBACK_POTENTIAL = "COMEBACK_POTENTIAL"
    ODDS_DRIFT = "ODDS_DRIFT"
    FAKE_PRESSURE = "FAKE_PRESSURE"


class AlertSeverity(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


# ─── Core entities ────────────────────────────────────────────────────────────

class Team(Base):
    __tablename__ = "teams"

    id = Column(Integer, primary_key=True)  # external API id
    name = Column(String(200), nullable=False)
    short_name = Column(String(50))
    country = Column(String(100))
    logo_url = Column(Text)
    venue = Column(String(200))
    founded = Column(Integer)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class League(Base):
    __tablename__ = "leagues"

    id = Column(Integer, primary_key=True)  # external API id
    name = Column(String(200), nullable=False)
    country = Column(String(100))
    logo_url = Column(Text)
    season = Column(Integer)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class Match(Base):
    __tablename__ = "matches"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    external_id = Column(BigInteger, unique=True, nullable=False, index=True)
    league_id = Column(Integer, ForeignKey("leagues.id"))
    home_team_id = Column(Integer, ForeignKey("teams.id"), nullable=False)
    away_team_id = Column(Integer, ForeignKey("teams.id"), nullable=False)
    scheduled_at = Column(DateTime(timezone=True), nullable=False)
    status = Column(SAEnum(MatchStatus), default=MatchStatus.SCHEDULED, index=True)
    minute = Column(Integer, default=0)
    home_score = Column(Integer, default=0)
    away_score = Column(Integer, default=0)
    venue = Column(String(200))
    referee = Column(String(200))
    season = Column(Integer)
    round = Column(String(100))
    raw_status = Column(String(50))
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    league = relationship("League", lazy="select")
    home_team = relationship("Team", foreign_keys=[home_team_id], lazy="select")
    away_team = relationship("Team", foreign_keys=[away_team_id], lazy="select")
    stats_snapshots = relationship("LiveStatsSnapshot", back_populates="match", lazy="select")
    predictions = relationship("Prediction", back_populates="match", lazy="select")
    alerts = relationship("Alert", back_populates="match", lazy="select")
    momentum_scores = relationship("MomentumScore", back_populates="match", lazy="select")

    __table_args__ = (
        Index("ix_matches_status_scheduled", "status", "scheduled_at"),
    )


# ─── Live data snapshots ───────────────────────────────────────────────────────

class LiveStatsSnapshot(Base):
    __tablename__ = "live_stats_snapshots"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    match_id = Column(UUID(as_uuid=True), ForeignKey("matches.id"), nullable=False, index=True)
    minute = Column(Integer, nullable=False)
    captured_at = Column(DateTime(timezone=True), default=utcnow, index=True)

    # Possession
    home_possession = Column(Float)
    away_possession = Column(Float)

    # Shots
    home_shots = Column(Integer, default=0)
    away_shots = Column(Integer, default=0)
    home_shots_on_target = Column(Integer, default=0)
    away_shots_on_target = Column(Integer, default=0)

    # Attacks
    home_attacks = Column(Integer, default=0)
    away_attacks = Column(Integer, default=0)
    home_dangerous_attacks = Column(Integer, default=0)
    away_dangerous_attacks = Column(Integer, default=0)

    # Set pieces
    home_corners = Column(Integer, default=0)
    away_corners = Column(Integer, default=0)
    home_fouls = Column(Integer, default=0)
    away_fouls = Column(Integer, default=0)

    # Cards
    home_yellow_cards = Column(Integer, default=0)
    away_yellow_cards = Column(Integer, default=0)
    home_red_cards = Column(Integer, default=0)
    away_red_cards = Column(Integer, default=0)

    # Advanced
    home_xg = Column(Float)
    away_xg = Column(Float)
    home_passes = Column(Integer, default=0)
    away_passes = Column(Integer, default=0)
    home_pass_accuracy = Column(Float)
    away_pass_accuracy = Column(Float)
    home_offsides = Column(Integer, default=0)
    away_offsides = Column(Integer, default=0)

    # Score at time of snapshot
    home_score = Column(Integer, default=0)
    away_score = Column(Integer, default=0)

    match = relationship("Match", back_populates="stats_snapshots")

    __table_args__ = (
        Index("ix_stats_snapshots_match_minute", "match_id", "minute"),
    )


class OddsSnapshot(Base):
    __tablename__ = "odds_snapshots"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    match_id = Column(UUID(as_uuid=True), ForeignKey("matches.id"), nullable=False, index=True)
    captured_at = Column(DateTime(timezone=True), default=utcnow, index=True)
    minute = Column(Integer)
    bookmaker = Column(String(100))

    # 1X2 odds
    home_win = Column(Float)
    draw = Column(Float)
    away_win = Column(Float)

    # Over/Under
    over_25 = Column(Float)
    under_25 = Column(Float)
    over_35 = Column(Float)
    under_35 = Column(Float)

    # Both teams to score
    btts_yes = Column(Float)
    btts_no = Column(Float)

    # Asian handicap
    asian_handicap_home = Column(Float)
    asian_handicap_away = Column(Float)
    asian_handicap_line = Column(Float)

    __table_args__ = (
        Index("ix_odds_snapshots_match_time", "match_id", "captured_at"),
    )


# ─── Analysis outputs ─────────────────────────────────────────────────────────

class MomentumScore(Base):
    __tablename__ = "momentum_scores"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    match_id = Column(UUID(as_uuid=True), ForeignKey("matches.id"), nullable=False, index=True)
    calculated_at = Column(DateTime(timezone=True), default=utcnow, index=True)
    minute = Column(Integer, nullable=False)

    # Momentum scores (0–1 scale, home perspective positive)
    home_momentum = Column(Float, nullable=False)
    away_momentum = Column(Float, nullable=False)
    momentum_delta = Column(Float)  # home - away

    # Sub-scores
    home_attack_intensity = Column(Float)
    away_attack_intensity = Column(Float)
    home_defensive_instability = Column(Float)
    away_defensive_instability = Column(Float)
    home_pressure_persistence = Column(Float)
    away_pressure_persistence = Column(Float)

    # Velocity (rate of change over last window)
    momentum_velocity = Column(Float)

    # Pattern flags
    is_fake_pressure_home = Column(Boolean, default=False)
    is_fake_pressure_away = Column(Boolean, default=False)
    tactical_collapse_detected = Column(Boolean, default=False)
    comeback_pattern_detected = Column(Boolean, default=False)
    sustained_pressure_home = Column(Boolean, default=False)
    sustained_pressure_away = Column(Boolean, default=False)

    match = relationship("Match", back_populates="momentum_scores")

    __table_args__ = (
        Index("ix_momentum_match_minute", "match_id", "minute"),
    )


class Prediction(Base):
    __tablename__ = "predictions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    match_id = Column(UUID(as_uuid=True), ForeignKey("matches.id"), nullable=False, index=True)
    generated_at = Column(DateTime(timezone=True), default=utcnow, index=True)
    minute = Column(Integer, nullable=False)

    # Goal probability
    home_goal_prob_5min = Column(Float)
    away_goal_prob_5min = Column(Float)
    home_goal_prob_15min = Column(Float)
    away_goal_prob_15min = Column(Float)

    # Match outcome
    home_win_prob = Column(Float)
    draw_prob = Column(Float)
    away_win_prob = Column(Float)

    # Over/Under
    over_25_prob = Column(Float)
    under_25_prob = Column(Float)
    over_35_prob = Column(Float)
    under_35_prob = Column(Float)

    # BTTS
    btts_prob = Column(Float)

    # Comeback
    home_comeback_prob = Column(Float)
    away_comeback_prob = Column(Float)
    no_more_goals_prob = Column(Float)

    # Confidence and model info
    confidence = Column(Float)
    model_version = Column(String(50))
    features_snapshot = Column(JSON)

    # AI explanation
    ai_explanation = Column(Text)
    ai_signals = Column(JSON)  # list of signal strings

    match = relationship("Match", back_populates="predictions")

    __table_args__ = (
        Index("ix_predictions_match_minute", "match_id", "minute"),
    )


class Alert(Base):
    __tablename__ = "alerts"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    match_id = Column(UUID(as_uuid=True), ForeignKey("matches.id"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, index=True)
    minute = Column(Integer)
    alert_type = Column(SAEnum(AlertType), nullable=False, index=True)
    severity = Column(SAEnum(AlertSeverity), nullable=False)
    title = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    confidence = Column(Float)
    supporting_stats = Column(JSON)
    is_read = Column(Boolean, default=False)
    is_sent = Column(Boolean, default=False)  # sent via Telegram/Discord

    match = relationship("Match", back_populates="alerts")

    __table_args__ = (
        Index("ix_alerts_match_created", "match_id", "created_at"),
        Index("ix_alerts_type_severity", "alert_type", "severity"),
    )


class MatchEvent(Base):
    """Goals, cards, substitutions, VAR decisions."""
    __tablename__ = "match_events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    match_id = Column(UUID(as_uuid=True), ForeignKey("matches.id"), nullable=False, index=True)
    external_id = Column(BigInteger, unique=True)
    minute = Column(Integer, nullable=False)
    extra_minute = Column(Integer)
    event_type = Column(String(50), nullable=False)  # goal, card, subst, var
    team_id = Column(Integer, ForeignKey("teams.id"))
    player_name = Column(String(200))
    player_assist = Column(String(200))
    detail = Column(String(200))
    comments = Column(Text)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        Index("ix_events_match_minute", "match_id", "minute"),
    )


class HistoricalResult(Base):
    """Stores resolved predictions for backtesting / model calibration."""
    __tablename__ = "historical_results"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    prediction_id = Column(UUID(as_uuid=True), ForeignKey("predictions.id"), nullable=False)
    match_id = Column(UUID(as_uuid=True), ForeignKey("matches.id"), nullable=False)
    resolved_at = Column(DateTime(timezone=True), default=utcnow)
    final_home_score = Column(Integer)
    final_away_score = Column(Integer)

    # What actually happened
    goal_scored_5min = Column(Boolean)
    goal_scored_15min = Column(Boolean)
    over_25_actual = Column(Boolean)
    over_35_actual = Column(Boolean)
    btts_actual = Column(Boolean)
    home_won = Column(Boolean)

    # Brier scores for calibration
    brier_score_goal = Column(Float)
    brier_score_over25 = Column(Float)


class User(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    email = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    is_active = Column(Boolean, default=True)
    is_admin = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    watchlist = Column(JSON, default=list)  # list of match external_ids
    alert_preferences = Column(JSON, default=dict)
