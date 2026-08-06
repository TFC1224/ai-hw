"""FastAPI app for the Decision Engine.

Endpoints:
    POST /decide  — given a 5-D state, return the chosen defender action.
    GET  /health  — liveness + config introspection (used by the controller).

Run locally:
    uvicorn decision_engine.app:app --host 0.0.0.0 --port 8000

Run via Docker:
    docker build -t decision_engine decision_engine/
    docker run --rm -p 8000:8000 decision_engine
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

# --- Make `experiments/` importable from this file's directory ---------------
# The decision_engine package lives at the repo root alongside `experiments/`.
# We add the repo root to sys.path so `from experiments...` works regardless
# of where uvicorn is invoked from.
_THIS_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _THIS_DIR.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

# Ensure the working directory is the repo root for relative imports inside
# experiments/ (e.g. `experiments/data_calibration/calibration.json`).
try:
    os.chdir(_REPO_ROOT)
except Exception:  # noqa: BLE001
    pass

from fastapi import FastAPI, HTTPException  # noqa: E402

from . import __version__  # noqa: E402
from .config import ServiceConfig, DEFAULT_ALGORITHM, DEFAULT_DEPTH  # noqa: E402
from .game_model import run_search  # noqa: E402
from .schemas import (  # noqa: E402
    DecideRequest,
    DecideResponse,
    HealthResponse,
    SearchStats,
)


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------

app = FastAPI(
    title="ai-MCTS Decision Engine",
    version=__version__,
    description=(
        "Game-theoretic defender-action recommender. "
        "Wraps alpha-beta / minimax / MCTS over the IntrusionGame "
        "zero-sum game model."
    ),
)

# Loaded once at startup so /health reflects the actual configuration.
_CFG = ServiceConfig.from_env()


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Liveness probe + config introspection."""

    return HealthResponse(
        status="ok",
        engine_version=__version__,
        algorithm=_CFG.algorithm,
        depth=_CFG.depth,
    )


@app.post("/decide", response_model=DecideResponse)
async def decide(req: DecideRequest) -> DecideResponse:
    """Run the configured search and return the chosen defender action.

    Algorithm / depth can be overridden per-request; if absent we fall back to
    the service-wide defaults.
    """

    algorithm = _CFG.algorithm
    depth = _CFG.depth
    timeout_sec = _CFG.timeout_sec

    # Pydantic v2 uses .model_dump(); v1 uses .dict().
    if hasattr(req, "model_dump"):
        state_dict = req.model_dump(exclude={"context"})
    else:
        state_dict = req.dict(exclude={"context"})

    start = time.perf_counter()
    try:
        action, confidence, rationale, stats, timeout_hit = run_search(
            state_dict,
            algorithm=algorithm,
            depth=depth,
            timeout_sec=timeout_sec,
            seed=hash(tuple(state_dict.values())) & 0xFFFF,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        # Last-resort safety net — return a deterministic defensive action.
        return DecideResponse(
            defender_action="observe",
            confidence=0.1,
            rationale=f"engine failure ({exc!r})",
            search_stats=SearchStats(
                algorithm=algorithm,
                elapsed_sec=time.perf_counter() - start,
                timeout_hit=True,
            ),
        )

    elapsed = time.perf_counter() - start
    return DecideResponse(
        defender_action=action,
        confidence=confidence,
        rationale=rationale,
        search_stats=SearchStats(
            nodes_visited=stats.nodes_visited,
            nodes_pruned=stats.nodes_pruned,
            depth_reached=stats.depth_reached,
            elapsed_sec=elapsed,
            algorithm=algorithm,
            timeout_hit=timeout_hit,
        ),
    )


# ---------------------------------------------------------------------------
# CLI entry point — `python -m decision_engine.app`
# ---------------------------------------------------------------------------

if __name__ == "__main__":  # pragma: no cover
    import uvicorn

    uvicorn.run(
        "decision_engine.app:app",
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "8000")),
        reload=False,
        workers=1,
    )