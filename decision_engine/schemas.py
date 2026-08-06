"""Pydantic schemas for the Decision Engine HTTP API.

Request: 5-dimensional state vector matching `State` in
`experiments/env/intrusion_game.py`.
Response: chosen defender action + search statistics.
"""

from __future__ import annotations

from typing import Any, Dict, Literal, Optional

# Backward-compatible Pydantic import (works on v1 and v2).
try:
    from pydantic import BaseModel, Field, field_validator
    _PYDANTIC_V2 = True
except ImportError:  # Pydantic v1
    from pydantic import BaseModel, Field, validator as field_validator
    _PYDANTIC_V2 = False


# Pydantic v1 compatibility: `field(...)` constraints work in both, but v1
# needs `allow_population_by_field_name` for alias support.


# Type alias for the supported defender actions. Keep in sync with
# `experiments/env/intrusion_game.IntrusionGame.defender_actions`.
DefenderAction = Literal[
    "observe",
    "alert",
    "block",
    "isolate",
    "raise_threshold",
    "reassign_resources",
]


class DecideRequest(BaseModel):
    """Request body for `POST /decide`.

    All five fields are required; the API does not tolerate partial states
    because alpha-beta needs a complete game state to run.
    """

    phase: int = Field(
        ...,
        ge=0,
        le=3,
        description="Attack kill-chain phase: 0=recon, 1=exploit, 2=priv-esc, 3=exfil.",
    )
    alerts: int = Field(
        ...,
        ge=0,
        description="Cumulative alert count since the start of the engagement.",
    )
    defender_budget: float = Field(
        ...,
        ge=0.0,
        le=20.0,
        description="Remaining defender budget (cost units).",
    )
    attacker_budget: float = Field(
        ...,
        ge=0.0,
        le=20.0,
        description="Remaining attacker budget.",
    )
    detection_prob: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Current IDS detection probability (0..1).",
    )

    # Optional context (router, src IP, ...) used only by the controller
    # to render the dispatch command — has no effect on the search.
    context: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Arbitrary context propagated to the dispatcher.",
    )

    @field_validator("defender_budget", "attacker_budget")
    @classmethod
    def _non_negative(cls, v: float) -> float:
        if v < 0:
            raise ValueError("budget must be non-negative")
        return float(v)


class SearchStats(BaseModel):
    """Diagnostic counters returned with each decision."""

    nodes_visited: int = 0
    nodes_pruned: int = 0
    depth_reached: int = 0
    elapsed_sec: float = 0.0
    algorithm: str = ""
    timeout_hit: bool = False


class DecideResponse(BaseModel):
    """Response body for `POST /decide`."""

    defender_action: DefenderAction
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Heuristic confidence in the chosen action (1.0 = searched).",
    )
    rationale: str = Field(
        default="",
        description="Short human-readable explanation of the choice.",
    )
    search_stats: SearchStats


class HealthResponse(BaseModel):
    """Response body for `GET /health`."""

    status: Literal["ok", "degraded"]
    engine_version: str
    algorithm: str
    depth: int


__all__ = [
    "DefenderAction",
    "DecideRequest",
    "DecideResponse",
    "SearchStats",
    "HealthResponse",
]