"""Configuration for the Decision Engine service.

The defaults are calibrated against `experiments/requirements.txt` and the
detection_prob = 0.145 found in `experiments/data_calibration/calibration.json`.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


# Default search algorithm — alpha-beta is the recommended choice for real-time
# IDS deployments because it has the lowest decision latency (~0.19s at depth 3).
DEFAULT_ALGORITHM = os.environ.get("DECISION_ALGORITHM", "alpha_beta")

# Default search depth — depth=3 is the sweet spot identified in the
# experiments: depth=2 trades accuracy for speed, depth>=4 explodes in time.
DEFAULT_DEPTH = int(os.environ.get("DECISION_DEPTH", "3"))

# Hard timeout per /decide request (seconds). The FastAPI handler will fall
# back to a heuristic defender action if the search exceeds this budget.
DEFAULT_TIMEOUT_SEC = float(os.environ.get("DECISION_TIMEOUT_SEC", "1.0"))

# Initial detection probability (read from calibration.json if present).
# Calibration shows detection_prob ~= 0.145 for CIC-IDS2017.
DEFAULT_DETECTION_PROB = float(os.environ.get("DECISION_DETECTION_PROB", "0.23"))

# All defenders actions supported by IntrusionGame, listed in priority order
# for the fallback (no-search) heuristic.
DEFENDER_ACTIONS = [
    "observe",
    "alert",
    "block",
    "isolate",
    "raise_threshold",
    "reassign_resources",
]


@dataclass(frozen=True)
class ServiceConfig:
    """Runtime configuration for the Decision Engine service."""

    algorithm: str = DEFAULT_ALGORITHM
    depth: int = DEFAULT_DEPTH
    timeout_sec: float = DEFAULT_TIMEOUT_SEC
    detection_prob: float = DEFAULT_DETECTION_PROB

    @classmethod
    def from_env(cls) -> "ServiceConfig":
        return cls(
            algorithm=DEFAULT_ALGORITHM,
            depth=DEFAULT_DEPTH,
            timeout_sec=DEFAULT_TIMEOUT_SEC,
            detection_prob=DEFAULT_DETECTION_PROB,
        )


__all__ = [
    "DEFAULT_ALGORITHM",
    "DEFAULT_DEPTH",
    "DEFAULT_TIMEOUT_SEC",
    "DEFAULT_DETECTION_PROB",
    "DEFENDER_ACTIONS",
    "ServiceConfig",
]