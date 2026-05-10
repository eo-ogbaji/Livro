"""
Prediction Engine — Bayesian + Poisson probability models.

Generates live-updated probabilities for:
  - Next goal within 5/15 minutes
  - Match outcome (1X2)
  - Over/under lines
  - Both teams to score
  - Comeback probability
  - No-more-goals probability

Uses rolling momentum weighting and Poisson rate adjustment.
"""
import math
from dataclasses import dataclass
from typing import Optional, List

from app.engines.momentum_engine import MomentumResult, StatSnapshot


@dataclass
class PredictionResult:
    home_goal_prob_5min: float
    away_goal_prob_5min: float
    home_goal_prob_15min: float
    away_goal_prob_15min: float
    home_win_prob: float
    draw_prob: float
    away_win_prob: float
    over_25_prob: float
    under_25_prob: float
    over_35_prob: float
    under_35_prob: float
    btts_prob: float
    home_comeback_prob: float
    away_comeback_prob: float
    no_more_goals_prob: float
    confidence: float
    model_version: str = "v2.0-bayesian-poisson"


class PredictionEngine:
    """
    Combines:
    1. Poisson rate models (base rates adjusted by momentum)
    2. Bayesian updating from live stats
    3. Minute-based fatigue / game-state adjustments
    """

    # Historical base goal rates per 90 min across top 5 leagues
    BASE_GOALS_PER_90 = 2.70
    # Poisson minute-rate (goals per minute)
    BASE_RATE_PER_MIN = BASE_GOALS_PER_90 / 90.0

    def calculate(
        self,
        snapshots: List[StatSnapshot],
        momentum: MomentumResult,
        minute: int,
        home_score: int,
        away_score: int,
        odds_snapshot: Optional[dict] = None,
    ) -> PredictionResult:
        """Main prediction calculation."""

        minutes_remaining = max(90 - minute, 1)

        # Estimate current team-level goal rates from momentum + xG pace
        home_rate, away_rate = self._estimate_rates(
            snapshots, momentum, minute, home_score, away_score
        )

        # Bayesian update using bookmaker odds if available
        if odds_snapshot:
            home_rate, away_rate = self._bayesian_update(
                home_rate, away_rate, odds_snapshot, minute
            )

        # Minute-based adjustments
        home_rate, away_rate = self._apply_game_state_adjustments(
            home_rate, away_rate, minute, home_score, away_score, momentum
        )

        # Next goal probabilities (Poisson CDF)
        h5 = self._poisson_prob_at_least_one(home_rate, 5)
        a5 = self._poisson_prob_at_least_one(away_rate, 5)
        h15 = self._poisson_prob_at_least_one(home_rate, 15)
        a15 = self._poisson_prob_at_least_one(away_rate, 15)

        # Over/under and match outcome
        home_remaining = home_rate * minutes_remaining
        away_remaining = away_rate * minutes_remaining
        total_expected = home_remaining + away_remaining
        current_total = home_score + away_score

        over_25 = self._prob_over_total(home_remaining, away_remaining, 2.5 - current_total)
        over_35 = self._prob_over_total(home_remaining, away_remaining, 3.5 - current_total)

        # Outcome probabilities via Dixon-Coles Poisson
        home_win, draw, away_win = self._match_outcome_probs(
            home_remaining, away_remaining, home_score, away_score
        )

        # BTTS
        btts = (1 - self._poisson_prob_zero(home_remaining)) * (1 - self._poisson_prob_zero(away_remaining))
        if home_score > 0:
            btts = 1 - self._poisson_prob_zero(away_remaining) if away_score == 0 else btts
        if away_score > 0:
            btts = 1 - self._poisson_prob_zero(home_remaining) if home_score == 0 else btts

        # Comeback probabilities
        home_comeback = self._comeback_prob(
            away_remaining, home_remaining, home_score, away_score, momentum, "home"
        )
        away_comeback = self._comeback_prob(
            home_remaining, away_remaining, away_score, home_score, momentum, "away"
        )

        # No more goals
        no_goals = (
            self._poisson_prob_zero(home_remaining) *
            self._poisson_prob_zero(away_remaining)
        )

        # Confidence: based on data richness and model agreement
        confidence = self._compute_confidence(snapshots, minute, odds_snapshot)

        return PredictionResult(
            home_goal_prob_5min=round(h5, 4),
            away_goal_prob_5min=round(a5, 4),
            home_goal_prob_15min=round(h15, 4),
            away_goal_prob_15min=round(a15, 4),
            home_win_prob=round(home_win, 4),
            draw_prob=round(draw, 4),
            away_win_prob=round(away_win, 4),
            over_25_prob=round(over_25, 4),
            under_25_prob=round(1 - over_25, 4),
            over_35_prob=round(over_35, 4),
            under_35_prob=round(1 - over_35, 4),
            btts_prob=round(min(btts, 1.0), 4),
            home_comeback_prob=round(home_comeback, 4),
            away_comeback_prob=round(away_comeback, 4),
            no_more_goals_prob=round(no_goals, 4),
            confidence=round(confidence, 4),
        )

    # ─── Rate estimation ───────────────────────────────────────────────────────

    def _estimate_rates(
        self,
        snapshots: List[StatSnapshot],
        momentum: MomentumResult,
        minute: int,
        home_score: int,
        away_score: int,
    ) -> tuple[float, float]:
        """Estimate instantaneous goal rates per minute for each team."""

        if not snapshots or minute == 0:
            return self.BASE_RATE_PER_MIN * 0.5, self.BASE_RATE_PER_MIN * 0.5

        # xG-based rate estimation (most accurate)
        latest = snapshots[-1]
        home_xg_rate = (latest.home_xg / max(minute, 1)) if latest.home_xg else None
        away_xg_rate = (latest.away_xg / max(minute, 1)) if latest.away_xg else None

        # Shot conversion approximation
        shots = latest.home_shots or 1
        home_shot_rate = latest.home_shots_on_target / max(shots, 1) * self.BASE_RATE_PER_MIN * 2

        shots = latest.away_shots or 1
        away_shot_rate = latest.away_shots_on_target / max(shots, 1) * self.BASE_RATE_PER_MIN * 2

        home_rate = home_xg_rate if home_xg_rate else home_shot_rate
        away_rate = away_xg_rate if away_xg_rate else away_shot_rate

        # Apply momentum multiplier
        home_rate *= (0.7 + momentum.home_momentum * 0.8)
        away_rate *= (0.7 + momentum.away_momentum * 0.8)

        # Clamp to reasonable range
        home_rate = max(min(home_rate, 0.12), 0.005)
        away_rate = max(min(away_rate, 0.12), 0.005)

        return home_rate, away_rate

    def _bayesian_update(
        self, home_rate: float, away_rate: float, odds: dict, minute: int
    ) -> tuple[float, float]:
        """
        Bayesian update: use implied odds probability as prior,
        blend with model estimate.
        Weight of odds prior increases with time (less data = trust odds more).
        """
        odds_weight = max(0.1, 0.5 - minute / 180.0)  # starts at 0.5, decays
        model_weight = 1.0 - odds_weight

        if odds.get("home_win") and odds["home_win"] > 1.0:
            implied_home = 1.0 / odds["home_win"]
            implied_away = 1.0 / odds.get("away_win", 3.0)
            total = implied_home + implied_away
            if total > 0:
                norm_home = implied_home / total
                norm_away = implied_away / total
                implied_home_rate = norm_home * self.BASE_RATE_PER_MIN * 1.5
                implied_away_rate = norm_away * self.BASE_RATE_PER_MIN * 1.5
                home_rate = model_weight * home_rate + odds_weight * implied_home_rate
                away_rate = model_weight * away_rate + odds_weight * implied_away_rate

        return home_rate, away_rate

    def _apply_game_state_adjustments(
        self, home_rate, away_rate, minute, home_score, away_score, momentum
    ) -> tuple[float, float]:
        """Apply game-state-specific multipliers."""

        # Fatigue: attacks increase in 60-75 min but efficiency drops slightly
        if 60 <= minute <= 75:
            home_rate *= 1.10
            away_rate *= 1.10
        # Late game desperation (losing teams push more)
        if minute > 75:
            score_diff = home_score - away_score
            if score_diff < 0:
                home_rate *= 1.25
                away_rate *= 0.85
            elif score_diff > 0:
                away_rate *= 1.25
                home_rate *= 0.85

        # Red card disadvantage
        # Already captured in momentum, but amplify
        if momentum.home_defensive_instability > 0.7:
            away_rate *= 1.15
        if momentum.away_defensive_instability > 0.7:
            home_rate *= 1.15

        # Tactical collapse
        if momentum.tactical_collapse_detected:
            if momentum.momentum_delta > 0:
                home_rate *= 1.20
            else:
                away_rate *= 1.20

        return home_rate, away_rate

    # ─── Probability math ─────────────────────────────────────────────────────

    def _poisson_prob_zero(self, rate_per_min: float, minutes: float = 1.0) -> float:
        """P(X=0) for Poisson with lambda = rate * minutes."""
        lam = rate_per_min * minutes
        return math.exp(-lam)

    def _poisson_prob_at_least_one(self, rate_per_min: float, minutes: float) -> float:
        """P(X >= 1) = 1 - P(X=0)."""
        return 1.0 - self._poisson_prob_zero(rate_per_min, minutes)

    def _prob_over_total(
        self, home_rate: float, away_rate: float, goals_needed: float
    ) -> float:
        """P(total goals >= goals_needed) using Poisson convolution."""
        if goals_needed <= 0:
            return 1.0

        lam_total = home_rate + away_rate
        # Sum P(X=0) + P(X=1) + ... up to floor(goals_needed) - 1
        k = int(math.floor(goals_needed))
        cdf = sum(
            math.exp(-lam_total) * (lam_total ** i) / math.factorial(i)
            for i in range(k)
        )
        return max(0.0, min(1.0, 1.0 - cdf))

    def _match_outcome_probs(
        self, home_rate: float, away_rate: float, home_score: int, away_score: int
    ) -> tuple[float, float, float]:
        """
        Compute win/draw/lose probabilities using Poisson models.
        Considers current score state.
        """
        max_goals = 8  # Truncated at 8 additional goals per side
        home_win = 0.0
        draw = 0.0
        away_win = 0.0
        lam_h = max(home_rate, 1e-6)
        lam_a = max(away_rate, 1e-6)

        for h in range(max_goals):
            for a in range(max_goals):
                p = (
                    math.exp(-lam_h) * lam_h ** h / math.factorial(h) *
                    math.exp(-lam_a) * lam_a ** a / math.factorial(a)
                )
                final_home = home_score + h
                final_away = away_score + a
                if final_home > final_away:
                    home_win += p
                elif final_home == final_away:
                    draw += p
                else:
                    away_win += p

        total = home_win + draw + away_win
        if total > 0:
            home_win /= total
            draw /= total
            away_win /= total

        return home_win, draw, away_win

    def _comeback_prob(
        self,
        attacker_rate: float,
        defender_rate: float,
        attacker_score: int,
        defender_score: int,
        momentum: MomentumResult,
        side: str,
    ) -> float:
        """Probability of team (side) staging a comeback."""
        deficit = defender_score - attacker_score
        if deficit <= 0:
            return 0.0

        if side == "home":
            mom_boost = momentum.home_momentum
        else:
            mom_boost = momentum.away_momentum

        # Need exactly `deficit` or more goals from attacker, fewer from defender
        # Simplified: P(attacker scores >= deficit, defender doesn't equalise)
        # This uses single-goal Poisson approximation
        comeback_minutes = 15.0  # assume 15-min window for comeback
        prob = (
            self._poisson_prob_at_least_one(attacker_rate * mom_boost * 1.2, comeback_minutes) *
            self._poisson_prob_zero(defender_rate, comeback_minutes) *
            (0.5 ** max(deficit - 1, 0))  # each additional deficit halves probability
        )
        return min(prob, 1.0)

    def _compute_confidence(
        self,
        snapshots: List[StatSnapshot],
        minute: int,
        odds: Optional[dict],
    ) -> float:
        """Confidence in predictions: more data = more confidence."""
        data_richness = min(len(snapshots) / 20.0, 1.0)  # 20 snapshots = full confidence
        minute_factor = min(minute / 30.0, 1.0)          # more into game = more confident
        odds_factor = 0.2 if odds else 0.0
        has_xg = 0.1 if snapshots and snapshots[-1].home_xg else 0.0
        return min(data_richness * 0.5 + minute_factor * 0.2 + odds_factor + has_xg, 1.0)
