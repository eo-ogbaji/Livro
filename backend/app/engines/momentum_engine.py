"""
Momentum Engine — the analytical core of Livro.

Computes multi-dimensional momentum scores from rolling stat snapshots.
Detects: sustained pressure, fake pressure, tactical collapse, comeback patterns.

All scores are in [0, 1] range unless noted otherwise.
"""
import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple
import numpy as np


@dataclass
class StatSnapshot:
    """A single time-series data point from LiveStatsSnapshot."""
    minute: int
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
    home_possession: float = 50.0
    away_possession: float = 50.0
    home_xg: float = 0.0
    away_xg: float = 0.0
    home_red_cards: int = 0
    away_red_cards: int = 0
    home_yellow_cards: int = 0
    away_yellow_cards: int = 0
    home_fouls: int = 0
    away_fouls: int = 0
    home_score: int = 0
    away_score: int = 0
    # Odds (optional, for drift signal)
    home_win_odds: Optional[float] = None
    away_win_odds: Optional[float] = None
    over_25_odds: Optional[float] = None


@dataclass
class MomentumResult:
    """Output of MomentumEngine.calculate()."""
    home_momentum: float
    away_momentum: float
    momentum_delta: float  # home - away, positive = home dominant
    momentum_velocity: float  # rate of change
    home_attack_intensity: float
    away_attack_intensity: float
    home_defensive_instability: float
    away_defensive_instability: float
    home_pressure_persistence: float
    away_pressure_persistence: float

    # Pattern flags
    is_fake_pressure_home: bool = False
    is_fake_pressure_away: bool = False
    tactical_collapse_detected: bool = False
    comeback_pattern_detected: bool = False
    sustained_pressure_home: bool = False
    sustained_pressure_away: bool = False

    # Human-readable signals for the AI layer
    signals: List[str] = field(default_factory=list)


class MomentumEngine:
    """
    Core momentum analysis engine.

    Uses weighted rolling windows to compute attack intensity,
    defensive instability, and pressure persistence scores.
    Detects patterns: fake pressure, tactical collapse, comeback potential.
    """

    # Feature weights (tuned empirically)
    W_DANGEROUS_ATTACKS = 0.30
    W_SHOTS_ON_TARGET = 0.25
    W_XG = 0.20
    W_CORNERS = 0.10
    W_POSSESSION_FINAL_THIRD = 0.10
    W_ODDS_DRIFT = 0.05

    # Fake pressure: high attacks but low conversion
    FAKE_PRESSURE_ATTACK_THRESHOLD = 0.7
    FAKE_PRESSURE_CONVERSION_MAX = 0.15

    # Sustained pressure: high persistence over window
    SUSTAINED_PRESSURE_THRESHOLD = 0.65
    SUSTAINED_PRESSURE_MIN_MINUTES = 7

    # Tactical collapse: rapid defensive instability increase
    COLLAPSE_VELOCITY_THRESHOLD = 0.08  # per minute

    def calculate(
        self,
        snapshots: List[StatSnapshot],
        window_minutes: int = 10,
        prev_momentum: Optional[float] = None,
    ) -> MomentumResult:
        """
        Calculate momentum from a list of snapshots.
        Uses the most recent `window_minutes` of data.
        """
        if not snapshots:
            return self._empty_result()

        latest = snapshots[-1]
        window = self._get_window(snapshots, window_minutes)

        # Compute deltas within the window (last - first)
        deltas = self._compute_deltas(window)

        # Attack intensity (how threatening are attacks right now)
        home_ai = self._attack_intensity(deltas, "home")
        away_ai = self._attack_intensity(deltas, "away")

        # Defensive instability (how much is the defense under stress)
        home_di = self._defensive_instability(deltas, latest, "home")
        away_di = self._defensive_instability(deltas, latest, "away")

        # Pressure persistence (sustained over the window)
        home_pp = self._pressure_persistence(window, "home")
        away_pp = self._pressure_persistence(window, "away")

        # Odds drift signal
        home_drift, away_drift = self._odds_drift_signal(window)

        # Combined momentum (weighted composite)
        home_momentum = self._combine(
            home_ai * 0.45,
            home_di * 0.20,
            home_pp * 0.25,
            home_drift * 0.10,
        )
        away_momentum = self._combine(
            away_ai * 0.45,
            away_di * 0.20,
            away_pp * 0.25,
            away_drift * 0.10,
        )

        # Normalize so they don't both equal 1.0
        total = home_momentum + away_momentum
        if total > 0:
            home_momentum = home_momentum / total * min(total, 1.0)
            away_momentum = away_momentum / total * min(total, 1.0)

        delta = home_momentum - away_momentum
        velocity = delta - (prev_momentum or 0.0)

        # Pattern detection
        is_fake_home = self._detect_fake_pressure(deltas, "home")
        is_fake_away = self._detect_fake_pressure(deltas, "away")
        collapse = self._detect_tactical_collapse(snapshots, window_minutes)
        comeback = self._detect_comeback(latest, delta)
        sustained_home = home_pp >= self.SUSTAINED_PRESSURE_THRESHOLD and len(window) >= self.SUSTAINED_PRESSURE_MIN_MINUTES
        sustained_away = away_pp >= self.SUSTAINED_PRESSURE_THRESHOLD and len(window) >= self.SUSTAINED_PRESSURE_MIN_MINUTES

        signals = self._generate_signals(
            latest, deltas, home_momentum, away_momentum, delta,
            home_ai, away_ai, home_di, away_di,
            is_fake_home, is_fake_away, collapse, comeback,
            sustained_home, sustained_away,
        )

        return MomentumResult(
            home_momentum=round(home_momentum, 4),
            away_momentum=round(away_momentum, 4),
            momentum_delta=round(delta, 4),
            momentum_velocity=round(velocity, 4),
            home_attack_intensity=round(home_ai, 4),
            away_attack_intensity=round(away_ai, 4),
            home_defensive_instability=round(home_di, 4),
            away_defensive_instability=round(away_di, 4),
            home_pressure_persistence=round(home_pp, 4),
            away_pressure_persistence=round(away_pp, 4),
            is_fake_pressure_home=is_fake_home,
            is_fake_pressure_away=is_fake_away,
            tactical_collapse_detected=collapse,
            comeback_pattern_detected=comeback,
            sustained_pressure_home=sustained_home,
            sustained_pressure_away=sustained_away,
            signals=signals,
        )

    # ─── Private helpers ───────────────────────────────────────────────────────

    def _get_window(self, snapshots: List[StatSnapshot], minutes: int) -> List[StatSnapshot]:
        if not snapshots:
            return []
        latest_minute = snapshots[-1].minute
        cutoff = latest_minute - minutes
        return [s for s in snapshots if s.minute >= cutoff]

    def _compute_deltas(self, window: List[StatSnapshot]) -> dict:
        """Returns per-field delta (latest - earliest) for the window."""
        if len(window) < 2:
            return {}
        first, last = window[0], window[-1]
        fields = [
            "home_shots", "away_shots",
            "home_shots_on_target", "away_shots_on_target",
            "home_attacks", "away_attacks",
            "home_dangerous_attacks", "away_dangerous_attacks",
            "home_corners", "away_corners",
            "home_xg", "away_xg",
            "home_fouls", "away_fouls",
        ]
        return {f: max(0, getattr(last, f, 0) - getattr(first, f, 0)) for f in fields}

    def _attack_intensity(self, deltas: dict, side: str) -> float:
        """Composite attack intensity for one side."""
        if not deltas:
            return 0.0
        da = deltas.get(f"{side}_dangerous_attacks", 0)
        sot = deltas.get(f"{side}_shots_on_target", 0)
        xg = deltas.get(f"{side}_xg", 0.0)
        corners = deltas.get(f"{side}_corners", 0)
        shots = max(deltas.get(f"{side}_shots", 1), 1)

        # Normalize each component (rough empirical maxima for 10-min windows)
        score = (
            min(da / 15.0, 1.0) * self.W_DANGEROUS_ATTACKS +
            min(sot / 5.0, 1.0) * self.W_SHOTS_ON_TARGET +
            min(xg / 0.5, 1.0) * self.W_XG +
            min(corners / 4.0, 1.0) * self.W_CORNERS
        )
        return min(score, 1.0)

    def _defensive_instability(self, deltas: dict, latest: StatSnapshot, defending_side: str) -> float:
        """
        How unstable is the defending side's defensive line.
        High instability = concede soon likely.
        """
        attacking_side = "away" if defending_side == "home" else "home"

        da = deltas.get(f"{attacking_side}_dangerous_attacks", 0)
        sot = deltas.get(f"{attacking_side}_shots_on_target", 0)
        fouls = deltas.get(f"{defending_side}_fouls", 0)
        red_cards = getattr(latest, f"{defending_side}_red_cards", 0)

        instability = (
            min(da / 12.0, 1.0) * 0.40 +
            min(sot / 5.0, 1.0) * 0.35 +
            min(fouls / 6.0, 1.0) * 0.10 +
            min(red_cards * 0.30, 0.15)  # red card is a major instability signal
        )
        return min(instability, 1.0)

    def _pressure_persistence(self, window: List[StatSnapshot], side: str) -> float:
        """Fraction of window minutes where this side was dominant in attacks."""
        if len(window) < 2:
            return 0.0
        dominant = 0
        for snap in window:
            home_da = snap.home_dangerous_attacks
            away_da = snap.away_dangerous_attacks
            if side == "home" and home_da > away_da:
                dominant += 1
            elif side == "away" and away_da > home_da:
                dominant += 1
        return dominant / len(window)

    def _odds_drift_signal(self, window: List[StatSnapshot]) -> Tuple[float, float]:
        """Detect odds shortening (indicates market agrees with momentum)."""
        if len(window) < 2:
            return 0.0, 0.0
        first = window[0]
        last = window[-1]
        home_drift, away_drift = 0.0, 0.0
        if first.home_win_odds and last.home_win_odds and first.home_win_odds > 0:
            # Odds shortening = prob increasing = positive signal
            drift = (first.home_win_odds - last.home_win_odds) / first.home_win_odds
            home_drift = max(0.0, min(drift * 2.0, 1.0))
        if first.away_win_odds and last.away_win_odds and first.away_win_odds > 0:
            drift = (first.away_win_odds - last.away_win_odds) / first.away_win_odds
            away_drift = max(0.0, min(drift * 2.0, 1.0))
        return home_drift, away_drift

    def _detect_fake_pressure(self, deltas: dict, side: str) -> bool:
        """High attack volume but very low shots on target / xG conversion = fake pressure."""
        attacks = deltas.get(f"{side}_attacks", 0)
        da = deltas.get(f"{side}_dangerous_attacks", 0)
        sot = deltas.get(f"{side}_shots_on_target", 0)
        xg = deltas.get(f"{side}_xg", 0.0)

        if attacks < 5:
            return False

        attack_intensity_raw = da / max(attacks, 1)
        conversion = (sot + xg * 2) / max(da, 1)

        return (
            attack_intensity_raw >= self.FAKE_PRESSURE_ATTACK_THRESHOLD and
            conversion <= self.FAKE_PRESSURE_CONVERSION_MAX
        )

    def _detect_tactical_collapse(self, snapshots: List[StatSnapshot], window: int) -> bool:
        """Rapid shift: a team had low pressure then suddenly extremely high pressure against them."""
        if len(snapshots) < window * 2:
            return False
        prev_window = snapshots[-(window * 2):-window]
        curr_window = snapshots[-window:]
        if not prev_window or not curr_window:
            return False

        def avg_da_against(snaps, side):
            opp = "away" if side == "home" else "home"
            vals = [getattr(s, f"{opp}_dangerous_attacks") for s in snaps]
            return sum(vals) / max(len(vals), 1)

        for side in ("home", "away"):
            prev_da = avg_da_against(prev_window, side)
            curr_da = avg_da_against(curr_window, side)
            if prev_da > 0 and (curr_da - prev_da) / max(prev_da, 1) > 1.5:
                return True
        return False

    def _detect_comeback(self, latest: StatSnapshot, momentum_delta: float) -> bool:
        """Losing side has strong recent momentum = comeback potential."""
        score_diff = latest.home_score - latest.away_score
        # Home is losing but has positive momentum
        if score_diff < 0 and momentum_delta > 0.25:
            return True
        # Away is losing but has positive momentum
        if score_diff > 0 and momentum_delta < -0.25:
            return True
        return False

    def _combine(self, *values: float) -> float:
        return min(sum(values), 1.0)

    def _empty_result(self) -> MomentumResult:
        return MomentumResult(
            home_momentum=0.5,
            away_momentum=0.5,
            momentum_delta=0.0,
            momentum_velocity=0.0,
            home_attack_intensity=0.0,
            away_attack_intensity=0.0,
            home_defensive_instability=0.0,
            away_defensive_instability=0.0,
            home_pressure_persistence=0.0,
            away_pressure_persistence=0.0,
        )

    def _generate_signals(
        self, latest, deltas, home_mom, away_mom, delta,
        home_ai, away_ai, home_di, away_di,
        fake_home, fake_away, collapse, comeback,
        sustained_home, sustained_away,
    ) -> List[str]:
        signals = []
        home_da = deltas.get("home_dangerous_attacks", 0)
        away_da = deltas.get("away_dangerous_attacks", 0)
        home_sot = deltas.get("home_shots_on_target", 0)
        away_sot = deltas.get("away_shots_on_target", 0)
        home_xg = deltas.get("home_xg", 0.0)
        away_xg = deltas.get("away_xg", 0.0)

        if home_da > 8:
            signals.append(f"Home team created {home_da} dangerous attacks in window")
        if away_da > 8:
            signals.append(f"Away team created {away_da} dangerous attacks in window")
        if home_sot >= 3:
            signals.append(f"Home side: {home_sot} shots on target in recent window")
        if away_sot >= 3:
            signals.append(f"Away side: {away_sot} shots on target in recent window")
        if home_xg > 0.3:
            signals.append(f"Home xG accumulation: {home_xg:.2f} in window — goal overdue")
        if away_xg > 0.3:
            signals.append(f"Away xG accumulation: {away_xg:.2f} in window — goal overdue")
        if home_ai > 0.7:
            signals.append("Home attack intensity critically high")
        if away_ai > 0.7:
            signals.append("Away attack intensity critically high")
        if home_di > 0.65:
            signals.append("Home defensive instability elevated — vulnerable to conceding")
        if away_di > 0.65:
            signals.append("Away defensive instability elevated — vulnerable to conceding")
        if fake_home:
            signals.append("Home pressure appears superficial — high volume, low quality")
        if fake_away:
            signals.append("Away pressure appears superficial — high volume, low quality")
        if collapse:
            signals.append("Tactical collapse detected — sudden defensive vulnerability")
        if comeback:
            signals.append("Comeback pattern: losing side building dangerous momentum")
        if sustained_home:
            signals.append("Home team sustaining high pressure over extended period")
        if sustained_away:
            signals.append("Away team sustaining high pressure over extended period")
        if latest.home_red_cards > 0:
            signals.append(f"Home team with {latest.home_red_cards} red card(s) — major disadvantage")
        if latest.away_red_cards > 0:
            signals.append(f"Away team with {latest.away_red_cards} red card(s) — major disadvantage")

        return signals
