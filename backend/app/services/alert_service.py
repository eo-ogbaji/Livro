"""
Alert Service — generates, stores, and broadcasts betting intelligence alerts.

Alert triggers:
- High momentum swing
- Possible next goal
- Over value detected
- Defensive collapse
- Comeback potential
- Odds drift
- Fake pressure
"""
import asyncio
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

import aiohttp
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import logger
from app.db.models import Alert, AlertType, AlertSeverity, Match
from app.db.redis_client import RedisCache, ALERTS_CHANNEL
from app.engines.momentum_engine import MomentumResult
from app.engines.prediction_engine import PredictionResult


def _severity_from_confidence(confidence: float) -> AlertSeverity:
    if confidence >= 0.80:
        return AlertSeverity.CRITICAL
    if confidence >= 0.65:
        return AlertSeverity.HIGH
    if confidence >= 0.50:
        return AlertSeverity.MEDIUM
    return AlertSeverity.LOW


class AlertService:
    def __init__(self, cache: RedisCache):
        self.cache = cache

    async def evaluate_and_create_alerts(
        self,
        session: AsyncSession,
        match: Match,
        home_team: str,
        away_team: str,
        momentum: MomentumResult,
        prediction: PredictionResult,
        ai_explanation: str,
    ) -> List[Alert]:
        """Evaluate all alert conditions and create alerts for triggered ones."""
        alerts: List[Alert] = []

        checks = [
            self._check_momentum_swing(match, home_team, away_team, momentum, prediction),
            self._check_next_goal(match, home_team, away_team, momentum, prediction),
            self._check_over_value(match, prediction, momentum),
            self._check_defensive_collapse(match, home_team, away_team, momentum),
            self._check_comeback(match, home_team, away_team, momentum, prediction),
            self._check_fake_pressure(match, home_team, away_team, momentum),
        ]

        for alert_data in checks:
            if alert_data is None:
                continue
            # Deduplicate: don't fire same alert type for same match within 5 minutes
            cache_key = f"alert_dedup:{match.id}:{alert_data['alert_type']}:{match.minute // 5}"
            if await self.cache.get_json(cache_key):
                continue
            await self.cache.set_json(cache_key, True, ttl=300)

            alert = Alert(
                match_id=match.id,
                minute=match.minute,
                alert_type=AlertType(alert_data["alert_type"]),
                severity=alert_data["severity"],
                title=alert_data["title"],
                message=alert_data["message"],
                confidence=alert_data["confidence"],
                supporting_stats=alert_data.get("supporting_stats", {}),
            )
            session.add(alert)
            alerts.append(alert)

        await session.flush()

        # Broadcast all new alerts via Redis pub/sub
        for alert in alerts:
            await self._broadcast_alert(alert, match, home_team, away_team)
            if settings.TELEGRAM_BOT_TOKEN and alert.severity in (AlertSeverity.HIGH, AlertSeverity.CRITICAL):
                await self._send_telegram(alert, home_team, away_team)
            if settings.DISCORD_WEBHOOK_URL and alert.severity in (AlertSeverity.HIGH, AlertSeverity.CRITICAL):
                await self._send_discord(alert, home_team, away_team)

        return alerts

    # ─── Alert condition checks ────────────────────────────────────────────────

    def _check_momentum_swing(
        self, match, home_team, away_team, momentum: MomentumResult, prediction: PredictionResult
    ) -> Optional[Dict]:
        threshold = settings.ALERT_MOMENTUM_THRESHOLD
        if abs(momentum.momentum_delta) < threshold:
            return None
        if abs(momentum.momentum_velocity) < 0.05:
            return None  # not a swing, just sustained dominance

        dominating = home_team if momentum.momentum_delta > 0 else away_team
        conf = min(abs(momentum.momentum_delta) * 1.2, 1.0)

        return {
            "alert_type": AlertType.HIGH_MOMENTUM_SWING,
            "severity": _severity_from_confidence(conf),
            "title": f"HIGH MOMENTUM SWING — {dominating}",
            "message": (
                f"{dominating} momentum surging (delta: {momentum.momentum_delta:+.2f}, "
                f"velocity: {momentum.momentum_velocity:+.3f}). "
                f"Attack intensity: {max(momentum.home_attack_intensity, momentum.away_attack_intensity):.2f}."
            ),
            "confidence": round(conf, 3),
            "supporting_stats": {
                "momentum_delta": momentum.momentum_delta,
                "momentum_velocity": momentum.momentum_velocity,
                "home_attack_intensity": momentum.home_attack_intensity,
                "away_attack_intensity": momentum.away_attack_intensity,
            },
        }

    def _check_next_goal(
        self, match, home_team, away_team, momentum: MomentumResult, prediction: PredictionResult
    ) -> Optional[Dict]:
        threshold = settings.ALERT_GOAL_PROB_THRESHOLD
        home_prob = prediction.home_goal_prob_5min
        away_prob = prediction.away_goal_prob_5min

        if home_prob < threshold and away_prob < threshold:
            return None

        if home_prob >= away_prob:
            scorer = home_team
            prob = home_prob
        else:
            scorer = away_team
            prob = away_prob

        return {
            "alert_type": AlertType.POSSIBLE_NEXT_GOAL,
            "severity": _severity_from_confidence(prob),
            "title": f"POSSIBLE NEXT GOAL — {scorer}",
            "message": (
                f"{scorer} has {prob:.0%} probability of scoring in next 5 minutes. "
                f"Defensive instability: {momentum.home_defensive_instability if scorer == away_team else momentum.away_defensive_instability:.2f}."
            ),
            "confidence": round(prob, 3),
            "supporting_stats": {
                "home_goal_prob_5min": home_prob,
                "away_goal_prob_5min": away_prob,
                "sustained_pressure_home": momentum.sustained_pressure_home,
                "sustained_pressure_away": momentum.sustained_pressure_away,
            },
        }

    def _check_over_value(
        self, match, prediction: PredictionResult, momentum: MomentumResult
    ) -> Optional[Dict]:
        if prediction.over_25_prob < 0.68:
            return None

        return {
            "alert_type": AlertType.OVER_VALUE_DETECTED,
            "severity": _severity_from_confidence(prediction.over_25_prob),
            "title": "OVER 2.5 VALUE DETECTED",
            "message": (
                f"Model gives {prediction.over_25_prob:.0%} probability to Over 2.5 goals. "
                f"BTTS: {prediction.btts_prob:.0%}. "
                f"Both teams showing attack intensity > 0.5."
            ),
            "confidence": round(prediction.over_25_prob, 3),
            "supporting_stats": {
                "over_25_prob": prediction.over_25_prob,
                "btts_prob": prediction.btts_prob,
                "over_35_prob": prediction.over_35_prob,
            },
        }

    def _check_defensive_collapse(
        self, match, home_team, away_team, momentum: MomentumResult
    ) -> Optional[Dict]:
        if not momentum.tactical_collapse_detected:
            return None
        collapsing = away_team if momentum.momentum_delta > 0 else home_team
        conf = (momentum.home_defensive_instability if collapsing == home_team
                else momentum.away_defensive_instability)

        return {
            "alert_type": AlertType.DEFENSIVE_COLLAPSE,
            "severity": _severity_from_confidence(conf),
            "title": f"DEFENSIVE COLLAPSE — {collapsing}",
            "message": (
                f"{collapsing}'s defense showing signs of tactical collapse. "
                f"Defensive instability score: {conf:.2f}. "
                "Sudden surge in dangerous attacks against detected."
            ),
            "confidence": round(conf, 3),
            "supporting_stats": {
                "tactical_collapse": True,
                "home_defensive_instability": momentum.home_defensive_instability,
                "away_defensive_instability": momentum.away_defensive_instability,
            },
        }

    def _check_comeback(
        self, match, home_team, away_team, momentum: MomentumResult, prediction: PredictionResult
    ) -> Optional[Dict]:
        if not momentum.comeback_pattern_detected:
            return None

        score_diff = match.home_score - match.away_score
        if score_diff < 0 and momentum.momentum_delta > 0:
            team = home_team
            prob = prediction.home_comeback_prob
        elif score_diff > 0 and momentum.momentum_delta < 0:
            team = away_team
            prob = prediction.away_comeback_prob
        else:
            return None

        if prob < 0.20:
            return None

        return {
            "alert_type": AlertType.COMEBACK_POTENTIAL,
            "severity": _severity_from_confidence(prob),
            "title": f"COMEBACK POTENTIAL — {team}",
            "message": (
                f"{team} trailing but building dangerous momentum (score: "
                f"{match.home_score}-{match.away_score}). "
                f"Comeback probability: {prob:.0%}. "
                f"Momentum delta: {momentum.momentum_delta:+.2f}."
            ),
            "confidence": round(prob, 3),
            "supporting_stats": {
                "comeback_prob": prob,
                "momentum_delta": momentum.momentum_delta,
                "home_score": match.home_score,
                "away_score": match.away_score,
            },
        }

    def _check_fake_pressure(
        self, match, home_team, away_team, momentum: MomentumResult
    ) -> Optional[Dict]:
        if not (momentum.is_fake_pressure_home or momentum.is_fake_pressure_away):
            return None
        team = home_team if momentum.is_fake_pressure_home else away_team

        return {
            "alert_type": AlertType.FAKE_PRESSURE,
            "severity": AlertSeverity.LOW,
            "title": f"FAKE PRESSURE — {team}",
            "message": (
                f"{team} generating high attack volume but very low conversion quality. "
                "High attacks but minimal shots on target/xG — avoid chasing goals."
            ),
            "confidence": 0.60,
            "supporting_stats": {
                "is_fake_pressure_home": momentum.is_fake_pressure_home,
                "is_fake_pressure_away": momentum.is_fake_pressure_away,
            },
        }

    # ─── Broadcast / notifications ────────────────────────────────────────────

    async def _broadcast_alert(
        self, alert: Alert, match, home_team: str, away_team: str
    ) -> None:
        payload = {
            "type": "alert",
            "id": str(alert.id),
            "match_id": str(alert.match_id),
            "match_label": f"{home_team} vs {away_team}",
            "minute": alert.minute,
            "alert_type": alert.alert_type.value,
            "severity": alert.severity.value,
            "title": alert.title,
            "message": alert.message,
            "confidence": alert.confidence,
            "supporting_stats": alert.supporting_stats,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        await self.cache.publish(ALERTS_CHANNEL, payload)

    async def _send_telegram(self, alert: Alert, home_team: str, away_team: str) -> None:
        emoji_map = {
            AlertSeverity.CRITICAL: "🔴",
            AlertSeverity.HIGH: "🟠",
            AlertSeverity.MEDIUM: "🟡",
            AlertSeverity.LOW: "⚪",
        }
        emoji = emoji_map.get(alert.severity, "⚪")
        text = (
            f"{emoji} *{alert.title}*\n"
            f"Match: {home_team} vs {away_team} | {alert.minute}'\n"
            f"{alert.message}\n"
            f"Confidence: {alert.confidence:.0%}"
        )
        try:
            async with aiohttp.ClientSession() as session:
                await session.post(
                    f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage",
                    json={
                        "chat_id": settings.TELEGRAM_CHAT_ID,
                        "text": text,
                        "parse_mode": "Markdown",
                    },
                    timeout=aiohttp.ClientTimeout(total=5),
                )
        except Exception as e:
            logger.warning("telegram_send_failed", error=str(e))

    async def _send_discord(self, alert: Alert, home_team: str, away_team: str) -> None:
        color_map = {
            AlertSeverity.CRITICAL: 0xFF0000,
            AlertSeverity.HIGH: 0xFF8C00,
            AlertSeverity.MEDIUM: 0xFFD700,
            AlertSeverity.LOW: 0x808080,
        }
        payload = {
            "embeds": [{
                "title": alert.title,
                "description": alert.message,
                "color": color_map.get(alert.severity, 0x808080),
                "fields": [
                    {"name": "Match", "value": f"{home_team} vs {away_team}", "inline": True},
                    {"name": "Minute", "value": str(alert.minute), "inline": True},
                    {"name": "Confidence", "value": f"{alert.confidence:.0%}", "inline": True},
                ],
            }]
        }
        try:
            async with aiohttp.ClientSession() as session:
                await session.post(
                    settings.DISCORD_WEBHOOK_URL,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=5),
                )
        except Exception as e:
            logger.warning("discord_send_failed", error=str(e))
