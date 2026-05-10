"""
Backtesting Engine — validates prediction accuracy against historical results.

Metrics:
  - Brier score (calibration)
  - Log loss
  - ROI simulation
  - Precision / Recall for alerts
  - Profit curves
"""
import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
import numpy as np


@dataclass
class BacktestRecord:
    match_id: str
    minute: int
    predicted_home_goal_5min: float
    predicted_over_25: float
    predicted_btts: float
    predicted_home_win: float
    predicted_draw: float
    predicted_away_win: float
    actual_goal_scored_5min: bool
    actual_over_25: bool
    actual_btts: bool
    actual_home_won: bool
    odds_over_25: Optional[float] = None
    odds_home_win: Optional[float] = None


@dataclass
class BacktestReport:
    total_records: int
    brier_score_goal: float
    brier_score_over25: float
    brier_score_btts: float
    log_loss_outcome: float

    # ROI
    roi_over25_strategy: float  # % ROI betting Over 2.5 when model > 0.65
    roi_next_goal_strategy: float
    total_bets: int
    winning_bets: int

    # Alert accuracy
    alert_precision: float
    alert_recall: float
    f1_score: float

    # By minute bucket
    calibration_by_minute: Dict[str, float] = field(default_factory=dict)


class BacktestEngine:
    """
    Runs backtests over historical prediction records.
    Evaluates model accuracy and simulated betting ROI.
    """

    def run(self, records: List[BacktestRecord]) -> BacktestReport:
        if not records:
            return self._empty_report()

        n = len(records)

        # Brier scores
        brier_goal = self._brier([r.predicted_home_goal_5min for r in records],
                                  [r.actual_goal_scored_5min for r in records])
        brier_o25 = self._brier([r.predicted_over_25 for r in records],
                                 [r.actual_over_25 for r in records])
        brier_btts = self._brier([r.predicted_btts for r in records],
                                  [r.actual_btts for r in records])

        # Log loss on outcome
        log_loss = self._log_loss(
            [(r.predicted_home_win, r.predicted_draw, r.predicted_away_win) for r in records],
            [r.actual_home_won for r in records],
        )

        # ROI simulation
        roi_o25, bets_o25, wins_o25 = self._simulate_roi_over25(records, threshold=0.65)
        roi_goal, bets_goal, wins_goal = self._simulate_roi_goal(records, threshold=0.60)

        total_bets = bets_o25 + bets_goal
        winning_bets = wins_o25 + wins_goal

        # Alert accuracy: treat predictions > 0.7 as "alert fired"
        precision, recall, f1 = self._alert_accuracy(records, threshold=0.70)

        # Calibration by minute bucket (0-30, 30-60, 60-90)
        calibration = self._calibration_by_minute(records)

        return BacktestReport(
            total_records=n,
            brier_score_goal=round(brier_goal, 4),
            brier_score_over25=round(brier_o25, 4),
            brier_score_btts=round(brier_btts, 4),
            log_loss_outcome=round(log_loss, 4),
            roi_over25_strategy=round(roi_o25, 2),
            roi_next_goal_strategy=round(roi_goal, 2),
            total_bets=total_bets,
            winning_bets=winning_bets,
            alert_precision=round(precision, 4),
            alert_recall=round(recall, 4),
            f1_score=round(f1, 4),
            calibration_by_minute=calibration,
        )

    def _brier(self, probs: List[float], actuals: List[bool]) -> float:
        """Mean Brier score: MSE of probability predictions."""
        return float(np.mean([(p - float(a)) ** 2 for p, a in zip(probs, actuals)]))

    def _log_loss(
        self, probs: List[Tuple[float, float, float]], actuals: List[bool]
    ) -> float:
        """Log loss for 3-way outcome (home/draw/away)."""
        eps = 1e-9
        losses = []
        for (hw, dr, aw), actual_home_won in zip(probs, actuals):
            # Simplified: only home win correct class
            p = max(hw if actual_home_won else (1 - hw), eps)
            losses.append(-math.log(p))
        return float(np.mean(losses))

    def _simulate_roi_over25(
        self, records: List[BacktestRecord], threshold: float
    ) -> Tuple[float, int, int]:
        """Simulate flat-stake betting on Over 2.5 when model confidence > threshold."""
        stake = 1.0
        profit = 0.0
        bets = 0
        wins = 0

        for r in records:
            if r.predicted_over_25 < threshold:
                continue
            if r.odds_over_25 is None or r.odds_over_25 <= 1.0:
                continue
            bets += 1
            if r.actual_over_25:
                profit += (r.odds_over_25 - 1) * stake
                wins += 1
            else:
                profit -= stake

        roi = (profit / max(bets, 1)) * 100
        return roi, bets, wins

    def _simulate_roi_goal(
        self, records: List[BacktestRecord], threshold: float
    ) -> Tuple[float, int, int]:
        """Simulate betting next-goal when model > threshold (at 1.5 odds assumption)."""
        stake = 1.0
        profit = 0.0
        bets = 0
        wins = 0
        assumed_odds = 1.6  # typical next-goal odds

        for r in records:
            if r.predicted_home_goal_5min < threshold:
                continue
            bets += 1
            if r.actual_goal_scored_5min:
                profit += (assumed_odds - 1) * stake
                wins += 1
            else:
                profit -= stake

        roi = (profit / max(bets, 1)) * 100
        return roi, bets, wins

    def _alert_accuracy(
        self, records: List[BacktestRecord], threshold: float
    ) -> Tuple[float, float, float]:
        tp = sum(1 for r in records if r.predicted_home_goal_5min >= threshold and r.actual_goal_scored_5min)
        fp = sum(1 for r in records if r.predicted_home_goal_5min >= threshold and not r.actual_goal_scored_5min)
        fn = sum(1 for r in records if r.predicted_home_goal_5min < threshold and r.actual_goal_scored_5min)

        precision = tp / max(tp + fp, 1)
        recall = tp / max(tp + fn, 1)
        f1 = 2 * precision * recall / max(precision + recall, 1e-9)
        return precision, recall, f1

    def _calibration_by_minute(self, records: List[BacktestRecord]) -> Dict[str, float]:
        buckets = {"0-30": [], "30-60": [], "60-90": []}
        for r in records:
            if r.minute < 30:
                buckets["0-30"].append((r.predicted_home_goal_5min, r.actual_goal_scored_5min))
            elif r.minute < 60:
                buckets["30-60"].append((r.predicted_home_goal_5min, r.actual_goal_scored_5min))
            else:
                buckets["60-90"].append((r.predicted_home_goal_5min, r.actual_goal_scored_5min))

        result = {}
        for bucket, pairs in buckets.items():
            if pairs:
                result[bucket] = round(self._brier([p for p, _ in pairs], [a for _, a in pairs]), 4)
            else:
                result[bucket] = None
        return result

    def _empty_report(self) -> BacktestReport:
        return BacktestReport(
            total_records=0,
            brier_score_goal=0.0,
            brier_score_over25=0.0,
            brier_score_btts=0.0,
            log_loss_outcome=0.0,
            roi_over25_strategy=0.0,
            roi_next_goal_strategy=0.0,
            total_bets=0,
            winning_bets=0,
            alert_precision=0.0,
            alert_recall=0.0,
            f1_score=0.0,
        )
