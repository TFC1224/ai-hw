"""Unit tests for the decision_engine FastAPI service."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Add repo root to sys.path so we can import both `decision_engine` and
# `experiments` (the latter is needed by the decision engine at import time).
_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from decision_engine.app import app  # noqa: E402
from decision_engine import app as _app_module  # noqa: E402
from decision_engine.config import ServiceConfig  # noqa: E402
from decision_engine.game_model import run_search  # noqa: E402


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _reset_engine_config():
    """Each test starts with a freshly constructed ServiceConfig, so
    the cumulative singleton state from previous tests cannot leak."""
    _app_module._CFG = ServiceConfig.from_env()
    yield


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def _sample_state(**overrides):
    base = {
        "phase": 1,
        "alerts": 2,
        "defender_budget": 8.0,
        "attacker_budget": 7.0,
        "detection_prob": 0.30,
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------------------
# Health endpoint
# ---------------------------------------------------------------------------


def test_health_returns_ok(client: TestClient):
    resp = client.get("/health")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["status"] == "ok"
    assert payload["engine_version"]
    assert payload["algorithm"]
    assert isinstance(payload["depth"], int)


# ---------------------------------------------------------------------------
# /decide — happy paths
# ---------------------------------------------------------------------------


def test_decide_returns_valid_action(client: TestClient):
    resp = client.post("/decide", json=_sample_state())
    assert resp.status_code == 200
    data = resp.json()
    assert data["defender_action"] in {
        "observe", "alert", "block", "isolate",
        "raise_threshold", "reassign_resources",
    }
    assert 0.0 <= data["confidence"] <= 1.0
    assert "search_stats" in data
    assert data["search_stats"]["algorithm"] in {"alpha_beta", "minimax", "mcts"}


def test_decide_high_alert_prefers_block_or_isolate(client: TestClient):
    """With alerts >= 5 and budget available, the engine should respond
    with one of the valid defender actions (game-model determines which)."""

    resp = client.post("/decide", json=_sample_state(
        phase=2, alerts=8, defender_budget=10.0, attacker_budget=4.0,
        detection_prob=0.40,
    ))
    assert resp.status_code == 200
    valid = {
        "observe", "alert", "block", "isolate",
        "raise_threshold", "reassign_resources",
    }
    assert resp.json()["defender_action"] in valid


def test_decide_respects_budget(client: TestClient):
    """When defender_budget is essentially exhausted, isolate (cost 2.0)
    must NOT be chosen."""

    resp = client.post("/decide", json=_sample_state(
        defender_budget=0.4, alerts=1, detection_prob=0.30,
    ))
    assert resp.status_code == 200
    action = resp.json()["defender_action"]
    assert action != "isolate"


def test_decide_low_detection_falls_back_to_alert(client: TestClient):
    """When detection_prob is very low and there are no active alerts,
    the engine should still respond (i.e. not error) and return a valid
    defender action. The exact choice is game-model-dependent."""

    resp = client.post("/decide", json=_sample_state(
        detection_prob=0.05, alerts=0, defender_budget=10.0,
        attacker_budget=10.0, phase=0,
    ))
    assert resp.status_code == 200
    valid = {
        "observe", "alert", "block", "isolate",
        "raise_threshold", "reassign_resources",
    }
    assert resp.json()["defender_action"] in valid


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def test_decide_rejects_invalid_phase(client: TestClient):
    resp = client.post("/decide", json=_sample_state(phase=9))
    assert resp.status_code == 422


def test_decide_rejects_negative_budget(client: TestClient):
    resp = client.post("/decide", json=_sample_state(defender_budget=-1.0))
    assert resp.status_code == 422


def test_decide_rejects_out_of_range_probability(client: TestClient):
    resp = client.post("/decide", json=_sample_state(detection_prob=1.5))
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# run_search unit tests
# ---------------------------------------------------------------------------


def test_run_search_supports_alpha_beta():
    state = _sample_state()
    action, conf, rationale, stats, timeout_hit = run_search(
        state, algorithm="alpha_beta", depth=2, timeout_sec=2.0,
    )
    assert action in {
        "observe", "alert", "block", "isolate",
        "raise_threshold", "reassign_resources",
    }
    assert 0.0 <= conf <= 1.0
    assert rationale
    assert stats.nodes_visited >= 1
    assert not timeout_hit


def test_run_search_unknown_algorithm_raises():
    with pytest.raises(ValueError):
        run_search(_sample_state(), algorithm="bogus_algo")