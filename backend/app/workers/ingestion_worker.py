"""
Main ingestion worker — orchestrates the full live analysis pipeline.

Pipeline per match (every LIVE_POLL_INTERVAL_SECONDS):
  1. Fetch live data (API-Football)
  2. Upsert match/stats to DB
  3. Run momentum engine
  4. Run prediction engine
  5. Run AI explanation (throttled)
  6. Generate & broadcast alerts
  7. Push to Redis pub/sub → WebSockets
"""
import asyncio
import json
from datetime import datetime, timezone
from typing import Dict, List, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import logger, setup_logging
from app.db.database import AsyncSessionLocal, create_all_tables
from app.db.models import Match, LiveStatsSnapshot, MomentumScore, Prediction, MatchStatus
from app.db.redis_client import get_redis, RedisCache, match_channel
from app.engines.momentum_engine import MomentumEngine, StatSnapshot
from app.engines.prediction_engine import PredictionEngine
from app.engines.ai_explanation import AIExplanationService
from app.ingestion.api_football import APIFootballClient
from app.ingestion.odds_api import OddsAPIClient
from app.ingestion.match_store import (
    upsert_match, store_stats_snapshot, store_odds_snapshot, store_match_events
)
from app.ingestion.normalizer import NormalizedMatch
from app.services.alert_service import AlertService


class LiveAnalysisPipeline:
    def __init__(self):
        self.momentum_engine = MomentumEngine()
        self.prediction_engine = PredictionEngine()
        self.ai_service = AIExplanationService()
        self.api_football = APIFootballClient()
        self.odds_client = OddsAPIClient()
        self._prev_momentum: Dict[str, float] = {}
        self._ai_throttle: Dict[str, float] = {}  # match_id -> last AI call timestamp

    async def run_forever(self) -> None:
        setup_logging()
        logger.info("ingestion_worker_starting")

        await create_all_tables()
        logger.info("database_tables_ready")

        redis = await get_redis()
        cache = RedisCache(redis)

        while True:
            try:
                await self._tick(cache)
            except Exception as e:
                logger.error("pipeline_tick_error", error=str(e), exc_info=True)
            await asyncio.sleep(settings.LIVE_POLL_INTERVAL_SECONDS)

    async def _tick(self, cache: RedisCache) -> None:
        """One full ingestion and analysis cycle."""
        live_matches = await self.api_football.get_live_matches(
            league_ids=settings.supported_leagues_list
        )
        logger.info("live_matches_fetched", count=len(live_matches))

        # Process each live match concurrently (with semaphore to avoid overload)
        sem = asyncio.Semaphore(10)
        tasks = [self._process_match(norm, cache, sem) for norm in live_matches]
        await asyncio.gather(*tasks, return_exceptions=True)

    async def _process_match(
        self,
        norm: NormalizedMatch,
        cache: RedisCache,
        sem: asyncio.Semaphore,
    ) -> None:
        async with sem:
            try:
                async with AsyncSessionLocal() as session:
                    await self._full_match_pipeline(session, norm, cache)
                    await session.commit()
            except Exception as e:
                logger.error(
                    "match_pipeline_error",
                    external_id=norm.external_id,
                    error=str(e),
                    exc_info=True,
                )

    async def _full_match_pipeline(
        self,
        session: AsyncSession,
        norm: NormalizedMatch,
        cache: RedisCache,
    ) -> None:
        # Fetch full stats
        stats = await self.api_football.get_fixture_stats(norm.external_id)
        norm.stats = stats

        # Fetch events
        events = await self.api_football.get_fixture_events(norm.external_id)
        norm.events = events

        # Persist to DB
        match = await upsert_match(session, norm)
        snapshot = await store_stats_snapshot(session, match, norm)
        await store_match_events(session, match, events)
        await session.flush()

        if match.status not in (MatchStatus.LIVE, MatchStatus.HALFTIME):
            return

        # Load recent snapshots for momentum window
        snapshots_db = await self._load_snapshots(session, match.id)
        stat_snapshots = self._db_snapshots_to_engine(snapshots_db)

        # Run momentum engine
        prev_delta = self._prev_momentum.get(str(match.id), 0.0)
        momentum = self.momentum_engine.calculate(
            stat_snapshots,
            window_minutes=settings.MOMENTUM_WINDOW_MINUTES,
            prev_momentum=prev_delta,
        )
        self._prev_momentum[str(match.id)] = momentum.momentum_delta

        # Persist momentum score
        mom_row = MomentumScore(
            match_id=match.id,
            minute=match.minute,
            home_momentum=momentum.home_momentum,
            away_momentum=momentum.away_momentum,
            momentum_delta=momentum.momentum_delta,
            momentum_velocity=momentum.momentum_velocity,
            home_attack_intensity=momentum.home_attack_intensity,
            away_attack_intensity=momentum.away_attack_intensity,
            home_defensive_instability=momentum.home_defensive_instability,
            away_defensive_instability=momentum.away_defensive_instability,
            home_pressure_persistence=momentum.home_pressure_persistence,
            away_pressure_persistence=momentum.away_pressure_persistence,
            is_fake_pressure_home=momentum.is_fake_pressure_home,
            is_fake_pressure_away=momentum.is_fake_pressure_away,
            tactical_collapse_detected=momentum.tactical_collapse_detected,
            comeback_pattern_detected=momentum.comeback_pattern_detected,
            sustained_pressure_home=momentum.sustained_pressure_home,
            sustained_pressure_away=momentum.sustained_pressure_away,
        )
        session.add(mom_row)

        # Run prediction engine
        latest_odds = await self._get_latest_odds(cache, match.external_id)
        prediction = self.prediction_engine.calculate(
            snapshots=stat_snapshots,
            momentum=momentum,
            minute=match.minute,
            home_score=match.home_score,
            away_score=match.away_score,
            odds_snapshot=latest_odds,
        )

        # AI explanation (throttled: max once per 3 minutes per match)
        ai_text = ""
        match_id_str = str(match.id)
        now = datetime.now(timezone.utc).timestamp()
        if now - self._ai_throttle.get(match_id_str, 0) > 180:
            self._ai_throttle[match_id_str] = now
            stats_context = self._build_stats_context(snapshot, match)
            ai_text, _ = await self.ai_service.explain_prediction(
                home_team=norm.home_team.name,
                away_team=norm.away_team.name,
                minute=match.minute,
                home_score=match.home_score,
                away_score=match.away_score,
                momentum=momentum,
                prediction=prediction,
                stats_context=stats_context,
            )

        # Persist prediction
        pred_row = Prediction(
            match_id=match.id,
            minute=match.minute,
            home_goal_prob_5min=prediction.home_goal_prob_5min,
            away_goal_prob_5min=prediction.away_goal_prob_5min,
            home_goal_prob_15min=prediction.home_goal_prob_15min,
            away_goal_prob_15min=prediction.away_goal_prob_15min,
            home_win_prob=prediction.home_win_prob,
            draw_prob=prediction.draw_prob,
            away_win_prob=prediction.away_win_prob,
            over_25_prob=prediction.over_25_prob,
            under_25_prob=prediction.under_25_prob,
            over_35_prob=prediction.over_35_prob,
            under_35_prob=prediction.under_35_prob,
            btts_prob=prediction.btts_prob,
            home_comeback_prob=prediction.home_comeback_prob,
            away_comeback_prob=prediction.away_comeback_prob,
            no_more_goals_prob=prediction.no_more_goals_prob,
            confidence=prediction.confidence,
            model_version=prediction.model_version,
            ai_explanation=ai_text,
            ai_signals=momentum.signals,
        )
        session.add(pred_row)
        await session.flush()

        # Alert evaluation
        alert_svc = AlertService(cache)
        await alert_svc.evaluate_and_create_alerts(
            session=session,
            match=match,
            home_team=norm.home_team.name,
            away_team=norm.away_team.name,
            momentum=momentum,
            prediction=prediction,
            ai_explanation=ai_text,
        )

        # Publish live update to Redis (→ WebSockets)
        payload = self._build_ws_payload(match, norm, momentum, prediction, ai_text)
        await cache.publish(match_channel(str(match.id)), payload)

        # Cache current match state for fast API reads
        await cache.set_json(
            f"match_state:{match.external_id}",
            payload,
            ttl=60,
        )

        logger.info(
            "match_processed",
            external_id=match.external_id,
            minute=match.minute,
            home_momentum=momentum.home_momentum,
            away_momentum=momentum.away_momentum,
        )

    # ─── Helpers ──────────────────────────────────────────────────────────────

    async def _load_snapshots(
        self, session: AsyncSession, match_id: UUID, limit: int = 40
    ) -> List[LiveStatsSnapshot]:
        result = await session.execute(
            select(LiveStatsSnapshot)
            .where(LiveStatsSnapshot.match_id == match_id)
            .order_by(LiveStatsSnapshot.captured_at.desc())
            .limit(limit)
        )
        return list(reversed(result.scalars().all()))

    def _db_snapshots_to_engine(self, snapshots: List[LiveStatsSnapshot]) -> List[StatSnapshot]:
        result = []
        for s in snapshots:
            result.append(StatSnapshot(
                minute=s.minute,
                home_shots=s.home_shots or 0,
                away_shots=s.away_shots or 0,
                home_shots_on_target=s.home_shots_on_target or 0,
                away_shots_on_target=s.away_shots_on_target or 0,
                home_attacks=s.home_attacks or 0,
                away_attacks=s.away_attacks or 0,
                home_dangerous_attacks=s.home_dangerous_attacks or 0,
                away_dangerous_attacks=s.away_dangerous_attacks or 0,
                home_corners=s.home_corners or 0,
                away_corners=s.away_corners or 0,
                home_possession=s.home_possession or 50.0,
                away_possession=s.away_possession or 50.0,
                home_xg=s.home_xg or 0.0,
                away_xg=s.away_xg or 0.0,
                home_red_cards=s.home_red_cards or 0,
                away_red_cards=s.away_red_cards or 0,
                home_yellow_cards=s.home_yellow_cards or 0,
                away_yellow_cards=s.away_yellow_cards or 0,
                home_fouls=s.home_fouls or 0,
                away_fouls=s.away_fouls or 0,
                home_score=s.home_score or 0,
                away_score=s.away_score or 0,
            ))
        return result

    async def _get_latest_odds(self, cache: RedisCache, external_id: int) -> Optional[dict]:
        return await cache.get_json(f"odds:{external_id}")

    def _build_stats_context(self, snapshot: Optional[LiveStatsSnapshot], match: Match) -> dict:
        if not snapshot:
            return {}
        return {
            "home_shots": snapshot.home_shots,
            "away_shots": snapshot.away_shots,
            "home_shots_on_target": snapshot.home_shots_on_target,
            "away_shots_on_target": snapshot.away_shots_on_target,
            "home_dangerous_attacks": snapshot.home_dangerous_attacks,
            "away_dangerous_attacks": snapshot.away_dangerous_attacks,
            "home_possession": snapshot.home_possession,
            "away_possession": snapshot.away_possession,
            "home_xg": snapshot.home_xg,
            "away_xg": snapshot.away_xg,
            "home_corners": snapshot.home_corners,
            "away_corners": snapshot.away_corners,
            "home_red_cards": snapshot.home_red_cards,
            "away_red_cards": snapshot.away_red_cards,
        }

    def _build_ws_payload(
        self, match, norm: NormalizedMatch,
        momentum, prediction, ai_text: str
    ) -> dict:
        return {
            "type": "match_update",
            "match_id": str(match.id),
            "external_id": match.external_id,
            "home_team": norm.home_team.name,
            "away_team": norm.away_team.name,
            "home_score": match.home_score,
            "away_score": match.away_score,
            "minute": match.minute,
            "status": match.status.value,
            "home_logo": norm.home_team.logo_url,
            "away_logo": norm.away_team.logo_url,
            "league_name": norm.league.name,
            "momentum": {
                "home": momentum.home_momentum,
                "away": momentum.away_momentum,
                "delta": momentum.momentum_delta,
                "velocity": momentum.momentum_velocity,
                "home_attack_intensity": momentum.home_attack_intensity,
                "away_attack_intensity": momentum.away_attack_intensity,
                "home_defensive_instability": momentum.home_defensive_instability,
                "away_defensive_instability": momentum.away_defensive_instability,
                "home_pressure_persistence": momentum.home_pressure_persistence,
                "away_pressure_persistence": momentum.away_pressure_persistence,
                "is_fake_pressure_home": momentum.is_fake_pressure_home,
                "is_fake_pressure_away": momentum.is_fake_pressure_away,
                "tactical_collapse": momentum.tactical_collapse_detected,
                "comeback_pattern": momentum.comeback_pattern_detected,
                "signals": momentum.signals,
            },
            "predictions": {
                "home_goal_5min": prediction.home_goal_prob_5min,
                "away_goal_5min": prediction.away_goal_prob_5min,
                "home_goal_15min": prediction.home_goal_prob_15min,
                "away_goal_15min": prediction.away_goal_prob_15min,
                "home_win": prediction.home_win_prob,
                "draw": prediction.draw_prob,
                "away_win": prediction.away_win_prob,
                "over_25": prediction.over_25_prob,
                "under_25": prediction.under_25_prob,
                "over_35": prediction.over_35_prob,
                "under_35": prediction.under_35_prob,
                "btts": prediction.btts_prob,
                "home_comeback": prediction.home_comeback_prob,
                "away_comeback": prediction.away_comeback_prob,
                "no_more_goals": prediction.no_more_goals_prob,
                "confidence": prediction.confidence,
            },
            "ai_explanation": ai_text,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }


if __name__ == "__main__":
    pipeline = LiveAnalysisPipeline()
    asyncio.run(pipeline.run_forever())
