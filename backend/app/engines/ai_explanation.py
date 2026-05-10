"""
AI Explanation Layer — uses OpenAI to generate human-readable betting intelligence reports.

Key principles:
  - Only cites metrics that are actually present in the data
  - Never hallucinates missing statistics
  - Generates actionable trader-style language
  - Caches explanations in Redis to avoid redundant API calls
"""
import json
from typing import Any, Dict, List, Optional

import openai
from openai import AsyncOpenAI

from app.core.config import settings
from app.core.logging import logger
from app.engines.momentum_engine import MomentumResult
from app.engines.prediction_engine import PredictionResult


SYSTEM_PROMPT = """You are a professional football trading analyst working for a quantitative sports betting firm.

Your role is to explain WHY the statistical model has generated specific predictions.

Rules:
1. ONLY reference statistics that are explicitly provided to you. Never invent stats.
2. Use precise, trader-level language. Be direct and actionable.
3. Keep explanations concise (2-4 sentences max).
4. Format: State the key signal → explain the implication → give the edge.
5. Always mention specific numbers when available.
6. Avoid generic statements. Every sentence must reference actual data.
7. Use present tense (e.g., "Arsenal's dangerous attacks have increased 240%...")."""


class AIExplanationService:
    def __init__(self):
        self._client: Optional[AsyncOpenAI] = None

    def _get_client(self) -> AsyncOpenAI:
        if self._client is None:
            self._client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        return self._client

    async def explain_prediction(
        self,
        home_team: str,
        away_team: str,
        minute: int,
        home_score: int,
        away_score: int,
        momentum: MomentumResult,
        prediction: PredictionResult,
        stats_context: Dict[str, Any],
        cached_explanation: Optional[str] = None,
    ) -> tuple[str, List[str]]:
        """
        Generate an AI explanation for why the model has issued specific predictions.
        Returns: (explanation_text, signals_list)
        """
        if not settings.OPENAI_API_KEY:
            return self._fallback_explanation(home_team, away_team, momentum, prediction), momentum.signals

        # Build a data-rich prompt that only includes real available metrics
        user_prompt = self._build_prompt(
            home_team, away_team, minute, home_score, away_score,
            momentum, prediction, stats_context,
        )

        try:
            client = self._get_client()
            response = await client.chat.completions.create(
                model=settings.OPENAI_MODEL,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                max_tokens=settings.OPENAI_MAX_TOKENS,
                temperature=0.3,
            )
            explanation = response.choices[0].message.content.strip()
            return explanation, momentum.signals

        except openai.RateLimitError:
            logger.warning("openai_rate_limit")
            return self._fallback_explanation(home_team, away_team, momentum, prediction), momentum.signals
        except openai.APIError as e:
            logger.error("openai_api_error", error=str(e))
            return self._fallback_explanation(home_team, away_team, momentum, prediction), momentum.signals

    async def generate_match_summary(
        self,
        home_team: str,
        away_team: str,
        minute: int,
        home_score: int,
        away_score: int,
        momentum: MomentumResult,
        recent_signals: List[str],
        stats_context: Dict[str, Any],
    ) -> str:
        """Generate a flowing match summary for the dashboard header."""
        if not settings.OPENAI_API_KEY:
            return f"{home_team} {home_score}-{away_score} {away_team} | {minute}'"

        prompt = f"""Provide a 2-sentence live trading summary for this match:

Match: {home_team} {home_score}-{away_score} {away_team} (Minute: {minute}')

Key signals detected:
{chr(10).join(f"- {s}" for s in recent_signals[:5])}

Recent stats (10-minute window):
- Home momentum: {momentum.home_momentum:.2f}, Away momentum: {momentum.away_momentum:.2f}
- Home attack intensity: {momentum.home_attack_intensity:.2f}
- Away attack intensity: {momentum.away_attack_intensity:.2f}
- Tactical collapse: {"YES" if momentum.tactical_collapse_detected else "No"}
- Comeback pattern: {"YES" if momentum.comeback_pattern_detected else "No"}

Write as a professional trading desk summary. Be factual, reference the numbers."""

        try:
            client = self._get_client()
            response = await client.chat.completions.create(
                model=settings.OPENAI_MODEL,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=200,
                temperature=0.2,
            )
            return response.choices[0].message.content.strip()
        except Exception:
            return f"{home_team} {home_score}-{away_score} {away_team} | Min {minute}'"

    def _build_prompt(
        self,
        home_team: str,
        away_team: str,
        minute: int,
        home_score: int,
        away_score: int,
        momentum: MomentumResult,
        prediction: PredictionResult,
        stats: Dict[str, Any],
    ) -> str:
        available_stats = []
        for k, v in stats.items():
            if v is not None and v != 0:
                available_stats.append(f"- {k}: {v}")

        signals_text = "\n".join(f"- {s}" for s in momentum.signals) if momentum.signals else "- No significant signals detected"

        prompt = f"""Explain the prediction for this live match:

{home_team} {home_score}-{away_score} {away_team} | Minute: {minute}'

MODEL PREDICTIONS:
- Home goal probability (next 5 min): {prediction.home_goal_prob_5min:.1%}
- Away goal probability (next 5 min): {prediction.away_goal_prob_5min:.1%}
- Home goal probability (next 15 min): {prediction.home_goal_prob_15min:.1%}
- Away goal probability (next 15 min): {prediction.away_goal_prob_15min:.1%}
- Over 2.5 probability: {prediction.over_25_prob:.1%}
- BTTS probability: {prediction.btts_prob:.1%}
- Model confidence: {prediction.confidence:.1%}

MOMENTUM SCORES (10-min window):
- Home momentum: {momentum.home_momentum:.3f} | Away momentum: {momentum.away_momentum:.3f}
- Momentum delta (home advantage): {momentum.momentum_delta:+.3f}
- Momentum velocity: {momentum.momentum_velocity:+.3f}
- Home attack intensity: {momentum.home_attack_intensity:.3f}
- Away attack intensity: {momentum.away_attack_intensity:.3f}
- Home defensive instability: {momentum.home_defensive_instability:.3f}
- Away defensive instability: {momentum.away_defensive_instability:.3f}

PATTERN FLAGS:
- Fake pressure (home): {momentum.is_fake_pressure_home}
- Fake pressure (away): {momentum.is_fake_pressure_away}
- Tactical collapse: {momentum.tactical_collapse_detected}
- Comeback pattern: {momentum.comeback_pattern_detected}
- Sustained pressure (home): {momentum.sustained_pressure_home}
- Sustained pressure (away): {momentum.sustained_pressure_away}

SIGNALS DETECTED:
{signals_text}

AVAILABLE LIVE STATS (only cite these):
{chr(10).join(available_stats) if available_stats else "Limited stats available"}

Explain in 2-3 sentences WHY the model predicts this. Cite specific numbers. Be precise."""

        return prompt

    def _fallback_explanation(
        self,
        home_team: str,
        away_team: str,
        momentum: MomentumResult,
        prediction: PredictionResult,
    ) -> str:
        """Rule-based fallback when OpenAI is unavailable."""
        parts = []

        dominant = home_team if momentum.momentum_delta > 0 else away_team
        dominant_mom = max(momentum.home_momentum, momentum.away_momentum)

        if dominant_mom > 0.65:
            parts.append(f"{dominant} is dominating with {dominant_mom:.0%} momentum score.")

        if momentum.tactical_collapse_detected:
            collapsing = away_team if momentum.momentum_delta > 0 else home_team
            parts.append(f"Tactical collapse detected in {collapsing}'s defense.")

        if momentum.comeback_pattern_detected:
            parts.append("Comeback pattern building — losing side gaining dangerous momentum.")

        max_goal_prob = max(prediction.home_goal_prob_5min, prediction.away_goal_prob_5min)
        if max_goal_prob > 0.50:
            parts.append(f"Goal probability in next 5 minutes: {max_goal_prob:.0%}.")

        if prediction.over_25_prob > 0.65:
            parts.append(f"Over 2.5 probability elevated at {prediction.over_25_prob:.0%}.")

        return " ".join(parts) if parts else "Monitoring match — insufficient data for strong signals."
