"""5-dimensional state schema for the translator -> decision engine pipeline.

A *State* is a plain dataclass with the same field semantics as
`experiments/env/intrusion_game.State`, but stripped to the five fields the
HTTP API actually accepts.

The translator is responsible for filling these from raw syslog lines.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Optional


# Bounds for sanity-checking LLM output. Anything outside these ranges is
# clamped (rather than rejected) so that one misparsed field does not break
# the whole pipeline.
PHASE_MIN, PHASE_MAX = 0, 3
ALERTS_MIN = 0
BUDGET_MIN, BUDGET_MAX = 0.0, 20.0
PROB_MIN, PROB_MAX = 0.0, 1.0


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


@dataclass
class StateVector:
    """The canonical 5-D state exchanged between translator, controller,
    and decision engine.

    Fields
    ------
    phase : int
        Attack kill-chain phase (0=recon, 1=exploit, 2=priv-esc, 3=exfil).
    alerts : int
        Cumulative alert count since the engagement started.
    defender_budget : float
        Remaining defender budget (cost units).
    attacker_budget : float
        Estimated remaining attacker budget.
    detection_prob : float
        Current IDS detection probability in [0, 1].
    source : str
        Free-form provenance (e.g. "llm:qwen3.5-35b", "regex:default").
    raw_excerpt : str
        Short excerpt of the syslog input that produced this state (for audit).
    """

    phase: int = 0
    alerts: int = 0
    defender_budget: float = 10.0
    attacker_budget: float = 10.0
    detection_prob: float = 0.23
    source: str = "default"
    raw_excerpt: str = ""

    # ---------- Validation -------------------------------------------------

    def clamp(self) -> "StateVector":
        """Return a new StateVector with every field inside the allowed range."""

        return StateVector(
            phase=int(_clamp(self.phase, PHASE_MIN, PHASE_MAX)),
            alerts=int(_clamp(self.alerts, ALERTS_MIN, 1_000_000)),
            defender_budget=_clamp(self.defender_budget, BUDGET_MIN, BUDGET_MAX),
            attacker_budget=_clamp(self.attacker_budget, BUDGET_MIN, BUDGET_MAX),
            detection_prob=_clamp(self.detection_prob, PROB_MIN, PROB_MAX),
            source=self.source,
            raw_excerpt=self.raw_excerpt[:200],
        )

    # ---------- Serialization ----------------------------------------------

    def to_dict(self, include_meta: bool = False) -> Dict[str, Any]:
        base = asdict(self)
        if not include_meta:
            base.pop("source", None)
            base.pop("raw_excerpt", None)
        return base

    def to_request_body(self) -> Dict[str, Any]:
        """Return only the five numeric fields — matches `DecideRequest`."""

        return {
            "phase": self.phase,
            "alerts": self.alerts,
            "defender_budget": self.defender_budget,
            "attacker_budget": self.attacker_budget,
            "detection_prob": self.detection_prob,
        }


# A canonical "no alerts / no engagement" baseline. Useful for cold-start
# when the controller boots up but no syslog has arrived yet.
BASELINE_STATE = StateVector(
    phase=0,
    alerts=0,
    defender_budget=10.0,
    attacker_budget=10.0,
    detection_prob=0.23,
    source="baseline",
    raw_excerpt="",
)


__all__ = [
    "StateVector",
    "BASELINE_STATE",
    "PHASE_MIN",
    "PHASE_MAX",
    "ALERTS_MIN",
    "BUDGET_MIN",
    "BUDGET_MAX",
    "PROB_MIN",
    "PROB_MAX",
]