from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.security import get_current_user
from app.db.database import get_db
from app.db.models import Match, MatchStatus, LiveStatsSnapshot, MomentumScore, Prediction
from app.db.redis_client import get_redis, RedisCache

router = APIRouter(prefix="/matches", tags=["matches"])


class MatchSummary(BaseModel):
    id: str
    external_id: int
    home_team: str
    away_team: str
    home_team_logo: Optional[str]
    away_team_logo: Optional[str]
    home_score: int
    away_score: int
    minute: int
    status: str
    league_name: Optional[str]
    home_momentum: Optional[float]
    away_momentum: Optional[float]
    momentum_delta: Optional[float]
    home_goal_5min: Optional[float]
    away_goal_5min: Optional[float]
    confidence: Optional[float]

    class Config:
        from_attributes = True


class MatchDetail(BaseModel):
    id: str
    external_id: int
    home_team: str
    away_team: str
    home_team_logo: Optional[str]
    away_team_logo: Optional[str]
    home_score: int
    away_score: int
    minute: int
    status: str
    league_name: Optional[str]
    venue: Optional[str]
    referee: Optional[str]
    latest_stats: Optional[dict]
    latest_momentum: Optional[dict]
    latest_prediction: Optional[dict]
    ai_explanation: Optional[str]
    ai_signals: Optional[list]

    class Config:
        from_attributes = True


@router.get("/live", response_model=List[MatchSummary])
async def get_live_matches(
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user),
):
    """Get all currently live matches with momentum scores."""
    # Try cache first
    redis = await get_redis()
    cache = RedisCache(redis)
    cached = await cache.get_json("live_matches_list")
    if cached:
        return cached

    result = await db.execute(
        select(Match)
        .where(Match.status.in_([MatchStatus.LIVE, MatchStatus.HALFTIME]))
        .options(
            selectinload(Match.home_team),
            selectinload(Match.away_team),
            selectinload(Match.league),
        )
        .order_by(Match.scheduled_at)
    )
    matches = result.scalars().all()

    summaries = []
    for m in matches:
        # Get latest momentum
        mom_result = await db.execute(
            select(MomentumScore)
            .where(MomentumScore.match_id == m.id)
            .order_by(MomentumScore.calculated_at.desc())
            .limit(1)
        )
        mom = mom_result.scalar_one_or_none()

        pred_result = await db.execute(
            select(Prediction)
            .where(Prediction.match_id == m.id)
            .order_by(Prediction.generated_at.desc())
            .limit(1)
        )
        pred = pred_result.scalar_one_or_none()

        summaries.append({
            "id": str(m.id),
            "external_id": m.external_id,
            "home_team": m.home_team.name if m.home_team else "",
            "away_team": m.away_team.name if m.away_team else "",
            "home_team_logo": m.home_team.logo_url if m.home_team else None,
            "away_team_logo": m.away_team.logo_url if m.away_team else None,
            "home_score": m.home_score,
            "away_score": m.away_score,
            "minute": m.minute,
            "status": m.status.value,
            "league_name": m.league.name if m.league else None,
            "home_momentum": mom.home_momentum if mom else None,
            "away_momentum": mom.away_momentum if mom else None,
            "momentum_delta": mom.momentum_delta if mom else None,
            "home_goal_5min": pred.home_goal_prob_5min if pred else None,
            "away_goal_5min": pred.away_goal_prob_5min if pred else None,
            "confidence": pred.confidence if pred else None,
        })

    await cache.set_json("live_matches_list", summaries, ttl=15)
    return summaries


@router.get("/{match_id}", response_model=MatchDetail)
async def get_match_detail(
    match_id: str,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user),
):
    """Get full match detail including latest momentum, predictions, and AI explanation."""
    # Try cache
    redis = await get_redis()
    cache = RedisCache(redis)
    cached = await cache.get_json(f"match_detail:{match_id}")
    if cached:
        return cached

    # Try by internal UUID first, then by external_id
    try:
        uuid = UUID(match_id)
        result = await db.execute(
            select(Match)
            .where(Match.id == uuid)
            .options(selectinload(Match.home_team), selectinload(Match.away_team), selectinload(Match.league))
        )
    except ValueError:
        result = await db.execute(
            select(Match)
            .where(Match.external_id == int(match_id))
            .options(selectinload(Match.home_team), selectinload(Match.away_team), selectinload(Match.league))
        )

    match = result.scalar_one_or_none()
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")

    # Latest stats snapshot
    snap_result = await db.execute(
        select(LiveStatsSnapshot)
        .where(LiveStatsSnapshot.match_id == match.id)
        .order_by(LiveStatsSnapshot.captured_at.desc())
        .limit(1)
    )
    snap = snap_result.scalar_one_or_none()

    # Latest momentum
    mom_result = await db.execute(
        select(MomentumScore)
        .where(MomentumScore.match_id == match.id)
        .order_by(MomentumScore.calculated_at.desc())
        .limit(1)
    )
    mom = mom_result.scalar_one_or_none()

    # Latest prediction
    pred_result = await db.execute(
        select(Prediction)
        .where(Prediction.match_id == match.id)
        .order_by(Prediction.generated_at.desc())
        .limit(1)
    )
    pred = pred_result.scalar_one_or_none()

    data = {
        "id": str(match.id),
        "external_id": match.external_id,
        "home_team": match.home_team.name if match.home_team else "",
        "away_team": match.away_team.name if match.away_team else "",
        "home_team_logo": match.home_team.logo_url if match.home_team else None,
        "away_team_logo": match.away_team.logo_url if match.away_team else None,
        "home_score": match.home_score,
        "away_score": match.away_score,
        "minute": match.minute,
        "status": match.status.value,
        "league_name": match.league.name if match.league else None,
        "venue": match.venue,
        "referee": match.referee,
        "latest_stats": _snap_to_dict(snap) if snap else None,
        "latest_momentum": _mom_to_dict(mom) if mom else None,
        "latest_prediction": _pred_to_dict(pred) if pred else None,
        "ai_explanation": pred.ai_explanation if pred else None,
        "ai_signals": pred.ai_signals if pred else None,
    }
    await cache.set_json(f"match_detail:{match_id}", data, ttl=20)
    return data


@router.get("/{match_id}/momentum-history")
async def get_momentum_history(
    match_id: str,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user),
):
    """Get full momentum score history for a match (for charts)."""
    try:
        uuid = UUID(match_id)
    except ValueError:
        result = await db.execute(select(Match).where(Match.external_id == int(match_id)))
        m = result.scalar_one_or_none()
        uuid = m.id if m else None

    if not uuid:
        raise HTTPException(status_code=404)

    result = await db.execute(
        select(MomentumScore)
        .where(MomentumScore.match_id == uuid)
        .order_by(MomentumScore.minute)
    )
    scores = result.scalars().all()
    return [_mom_to_dict(s) for s in scores]


@router.get("/{match_id}/stats-history")
async def get_stats_history(
    match_id: str,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user),
):
    """Get stats snapshot history for charts."""
    try:
        uuid = UUID(match_id)
    except ValueError:
        result = await db.execute(select(Match).where(Match.external_id == int(match_id)))
        m = result.scalar_one_or_none()
        uuid = m.id if m else None

    if not uuid:
        raise HTTPException(status_code=404)

    result = await db.execute(
        select(LiveStatsSnapshot)
        .where(LiveStatsSnapshot.match_id == uuid)
        .order_by(LiveStatsSnapshot.minute)
    )
    return [_snap_to_dict(s) for s in result.scalars().all()]


# ─── Serializers ──────────────────────────────────────────────────────────────

def _snap_to_dict(s: LiveStatsSnapshot) -> dict:
    return {
        "minute": s.minute,
        "home_possession": s.home_possession,
        "away_possession": s.away_possession,
        "home_shots": s.home_shots,
        "away_shots": s.away_shots,
        "home_shots_on_target": s.home_shots_on_target,
        "away_shots_on_target": s.away_shots_on_target,
        "home_attacks": s.home_attacks,
        "away_attacks": s.away_attacks,
        "home_dangerous_attacks": s.home_dangerous_attacks,
        "away_dangerous_attacks": s.away_dangerous_attacks,
        "home_corners": s.home_corners,
        "away_corners": s.away_corners,
        "home_xg": s.home_xg,
        "away_xg": s.away_xg,
        "home_red_cards": s.home_red_cards,
        "away_red_cards": s.away_red_cards,
        "home_yellow_cards": s.home_yellow_cards,
        "away_yellow_cards": s.away_yellow_cards,
        "captured_at": s.captured_at.isoformat() if s.captured_at else None,
    }


def _mom_to_dict(m: MomentumScore) -> dict:
    return {
        "minute": m.minute,
        "home_momentum": m.home_momentum,
        "away_momentum": m.away_momentum,
        "momentum_delta": m.momentum_delta,
        "momentum_velocity": m.momentum_velocity,
        "home_attack_intensity": m.home_attack_intensity,
        "away_attack_intensity": m.away_attack_intensity,
        "home_defensive_instability": m.home_defensive_instability,
        "away_defensive_instability": m.away_defensive_instability,
        "is_fake_pressure_home": m.is_fake_pressure_home,
        "is_fake_pressure_away": m.is_fake_pressure_away,
        "tactical_collapse": m.tactical_collapse_detected,
        "comeback_pattern": m.comeback_pattern_detected,
        "calculated_at": m.calculated_at.isoformat() if m.calculated_at else None,
    }


def _pred_to_dict(p: Prediction) -> dict:
    return {
        "minute": p.minute,
        "home_goal_5min": p.home_goal_prob_5min,
        "away_goal_5min": p.away_goal_prob_5min,
        "home_goal_15min": p.home_goal_prob_15min,
        "away_goal_15min": p.away_goal_prob_15min,
        "home_win": p.home_win_prob,
        "draw": p.draw_prob,
        "away_win": p.away_win_prob,
        "over_25": p.over_25_prob,
        "under_25": p.under_25_prob,
        "over_35": p.over_35_prob,
        "under_35": p.under_35_prob,
        "btts": p.btts_prob,
        "home_comeback": p.home_comeback_prob,
        "away_comeback": p.away_comeback_prob,
        "no_more_goals": p.no_more_goals_prob,
        "confidence": p.confidence,
        "generated_at": p.generated_at.isoformat() if p.generated_at else None,
    }
