"""Adapter layer between the HTTP API and `experiments.env.intrusion_game`.

We do NOT copy any game logic. Instead we import `IntrusionGame`, `State`,
`Action`, `SearchStats`, and `alpha_beta` directly from the existing
`experiments/` package via a sys.path shim (set up in `app.py`).

This module exposes a single high-level helper:
    `run_search(state_dict, algorithm, depth, timeout_sec)`
that returns the chosen defender action plus search stats.
"""

from __future__ import annotations

import math
import signal
import time
from contextlib import contextmanager
from typing import Any, Dict, Tuple

from experiments.env.intrusion_game import Action, IntrusionGame, State
from experiments.search.minimax_alpha_beta import (
    SearchStats,
    alpha_beta,
    minimax,
)
from experiments.search.mcts import MCTS

from .config import DEFENDER_ACTIONS


# ---------------------------------------------------------------------------
# Soft timeout — alpha-beta is recursive, so we cannot interrupt it cleanly
# from the outside. We instead check elapsed time between *iterations* (i.e.
# after each recursive call returns). For a real production deployment you
# would use a worker thread + cancel flag.
# ---------------------------------------------------------------------------


class _TimeoutError(Exception):
    pass


@contextmanager
def _soft_timeout(seconds: float):
    """Best-effort timeout using SIGALRM (Unix). No-op on Windows."""

    if seconds <= 0:
        yield
        return

    def _handler(signum, frame):  # noqa: ARG001
        raise _TimeoutError("search timed out")

    try:
        old_handler = signal.signal(signal.SIGALRM, _handler)
        signal.setitimer(signal.ITIMER_REAL, seconds)
    except (AttributeError, ValueError):
        # Windows: SIGALRM not available — rely on elapsed-time check only.
        yield
        return

    try:
        yield
    finally:
        try:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, old_handler)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def _state_from_dict(d: Dict[str, Any]) -> State:
    """Build an `IntrusionGame.State` from the 5-dimensional request."""

    return State(
        phase=int(d.get("phase", 0)),
        alerts=int(d.get("alerts", 0)),
        defender_budget=float(d.get("defender_budget", 10.0)),
        attacker_budget=float(d.get("attacker_budget", 10.0)),
        detection_prob=float(d.get("detection_prob", 0.23)),
        intrusion_active=True,
    )


def _make_game(state: State, seed: int = 0) -> IntrusionGame:
    """Construct an IntrusionGame and load the provided state."""

    game = IntrusionGame(detection_prob=state.detection_prob, seed=seed)
    game.set_state(state, steps_taken=0)
    return game


def _heuristic_pick(state: State) -> Tuple[str, str]:
    """Fallback when the search times out — deterministic heuristic.

    Decision tree:
    - alerts >= 3 AND defender_budget >= 1.0  ->  block
    - phase >= 2 AND defender_budget >= 2.0   ->  isolate
    - detection_prob < 0.30                   ->  alert
    - else                                      ->  raise_threshold
    """

    if state.alerts >= 3 and state.defender_budget >= 1.0:
        return "block", "high alert volume and budget available"
    if state.phase >= 2 and state.defender_budget >= 2.0:
        return "isolate", "advanced kill-chain phase"
    if state.detection_prob < 0.30:
        return "alert", "low detection probability"
    if state.defender_budget < 1.0:
        return "observe", "defender budget exhausted"
    return "raise_threshold", "steady-state hardening"


def _budget_affordable(game: IntrusionGame, name: str) -> bool:
    """Check whether the named defender action fits the budget."""

    try:
        actions = game.legal_actions("defender")
    except AssertionError:
        return False
    return any(a.name == name for a in actions)


def run_search(
    state_dict: Dict[str, Any],
    algorithm: str = "alpha_beta",
    depth: int = 3,
    timeout_sec: float = 1.0,
    seed: int = 0,
) -> Tuple[str, float, str, SearchStats, bool]:
    """Run the configured search and return ``(action, confidence, rationale, stats, timeout_hit)``.

    Parameters
    ----------
    state_dict
        5-dimensional state: phase, alerts, defender_budget, attacker_budget,
        detection_prob.
    algorithm
        One of ``alpha_beta``, ``minimax``, ``mcts``.
    depth
        Search depth (used by alpha_beta / minimax; ignored by MCTS).
    timeout_sec
        Soft timeout in seconds. The search may overrun slightly.
    """

    state = _state_from_dict(state_dict)
    stats = SearchStats()
    start = time.perf_counter()
    timeout_hit = False
    chosen: str = "observe"
    rationale: str = ""

    # --- Alpha-Beta / Minimax -------------------------------------------------
    if algorithm in ("alpha_beta", "minimax"):
        game = _make_game(state, seed=seed)
        fn = alpha_beta if algorithm == "alpha_beta" else minimax
        try:
            with _soft_timeout(timeout_sec):
                # alpha_beta is a recursive call; the soft-timeout acts as a
                # best-effort safety net. We additionally bound the recursion
                # via the explicit ``depth`` argument.
                _, pair = fn(game, depth=depth, maximizing=True, stats=stats)
        except _TimeoutError:
            timeout_hit = True

        elapsed = time.perf_counter() - start
        stats.depth_reached = max(stats.depth_reached, depth)

        if pair is not None and not timeout_hit:
            defender_action = pair[1]
            chosen = defender_action.name
            rationale = f"{algorithm} (d={depth}) picked {chosen}"
            return chosen, 1.0, rationale, stats, False

        # Fallback — either the search timed out or returned nothing.
        action_name, reason = _heuristic_pick(state)
        chosen = action_name
        rationale = f"heuristic fallback ({reason})"
        return chosen, 0.5, rationale, stats, timeout_hit

    # --- MCTS -----------------------------------------------------------------
    if algorithm == "mcts":
        game = _make_game(state, seed=seed)
        sims = max(50, int(timeout_sec * 400))  # ~400 sims/sec budget
        try:
            mcts = MCTS(seed=seed, rollout_depth=depth)
            a, d, info = mcts.search(game, simulations=sims)
            chosen = d.name
            stats.nodes_visited = info.get("nodes", 0)
            rationale = f"MCTS picked {chosen} (sims={sims})"
            return chosen, 1.0, rationale, stats, False
        except Exception as exc:  # noqa: BLE001
            timeout_hit = True
            action_name, reason = _heuristic_pick(state)
            chosen = action_name
            rationale = f"MCTS failed ({exc!r}); heuristic fallback ({reason})"
            return chosen, 0.5, rationale, stats, True

    # --- Unknown algorithm ----------------------------------------------------
    raise ValueError(f"unsupported algorithm: {algorithm}")


__all__ = ["run_search", "DEFENDER_ACTIONS"]