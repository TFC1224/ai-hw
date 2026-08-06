"""Unit tests for translator.log_parser.

These tests do NOT require an LLM API key — they exercise the regex
backend, the JSON-extraction logic, and the public dispatch table.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from translator.log_parser import (  # noqa: E402
    parse_batch,
    parse_one,
    parse_with_regex,
)
from translator.prompts import get_api_key  # noqa: E402
from translator.schemas import BASELINE_STATE, StateVector  # noqa: E402


# ---------------------------------------------------------------------------
# Regex backend
# ---------------------------------------------------------------------------


def test_regex_empty_returns_baseline():
    vec = parse_with_regex("")
    assert vec.phase == BASELINE_STATE.phase
    assert vec.alerts == BASELINE_STATE.alerts
    assert vec.source == "regex:keyword"


def test_regex_portscan_maps_to_phase_0():
    line = "May 12 10:14:22 router1 SEC: PortScan detected from 10.0.0.5"
    vec = parse_with_regex(line)
    assert vec.phase == 0
    assert vec.detection_prob >= 0.4
    assert "regex:keyword" in vec.source


def test_regex_dos_maps_to_phase_1():
    vec = parse_with_regex("Suricata: DDoS attack detected, 50000 packets/sec")
    assert vec.phase in (1, 2)
    assert vec.alerts >= 1


def test_regex_botnet_maps_to_phase_3():
    vec = parse_with_regex("ET TROJAN Botnet C2 beacon observed outgoing traffic")
    assert vec.phase == 3
    assert vec.detection_prob >= 0.7


def test_regex_sql_injection_maps_to_phase_1():
    vec = parse_with_regex("ET EXPLOIT SQL Injection attempt from 203.0.113.5")
    assert vec.phase == 1


def test_regex_packet_count_controls_alerts():
    vec = parse_with_regex("ACL denied tcp 10.0.0.5 1 packet")
    assert vec.alerts >= 1


# ---------------------------------------------------------------------------
# Batch API
# ---------------------------------------------------------------------------


def test_parse_batch_skips_empty_lines():
    lines = ["", "ACL denied tcp 10.0.0.5 1 packet", "", "PortScan detected"]
    vecs = parse_batch(lines)
    assert len(vecs) == 2
    assert all(isinstance(v, StateVector) for v in vecs)


def test_parse_batch_preserves_order():
    lines = [
        "ACL denied tcp 10.0.0.5 1 packet",  # baseline-ish
        "ET TROJAN Botnet C2 beacon",         # phase 3
        "PortScan from 10.0.0.6",             # phase 0
    ]
    vecs = parse_batch(lines)
    assert vecs[0].phase in (0, 1)
    assert vecs[1].phase == 3
    assert vecs[2].phase == 0


# ---------------------------------------------------------------------------
# Clamping / dispatch
# ---------------------------------------------------------------------------


def test_state_vector_clamping():
    vec = StateVector(
        phase=99,
        alerts=-5,
        defender_budget=100.0,
        detection_prob=2.0,
    )
    fixed = vec.clamp()
    assert 0 <= fixed.phase <= 3
    assert fixed.alerts >= 0
    assert 0.0 <= fixed.defender_budget <= 20.0
    assert 0.0 <= fixed.detection_prob <= 1.0


def test_to_request_body_only_keeps_five_fields():
    vec = StateVector(source="regex:test", raw_excerpt="hello")
    body = vec.to_request_body()
    assert set(body.keys()) == {
        "phase", "alerts", "defender_budget", "attacker_budget", "detection_prob",
    }


def test_parse_one_falls_back_when_unknown_backend(monkeypatch):
    """An unknown backend name should default to regex (not crash)."""

    monkeypatch.setenv("TRANSLATOR_BACKEND", "bogus")
    vec = parse_one("PortScan from 10.0.0.5")
    # The fallback path uses regex
    assert vec.source.startswith("regex")


# ---------------------------------------------------------------------------
# API-key fallback
# ---------------------------------------------------------------------------


def test_get_api_key_resolves_without_env(monkeypatch):
    """The bundled fallback key (实验平台以及api.md) should resolve when the
    env var is unset, so developer laptops can run `--translator-backend llm`
    immediately. Setting LLM_API_KEY must still take precedence."""

    monkeypatch.delenv("LLM_API_KEY", raising=False)
    key = get_api_key()
    assert isinstance(key, str) and len(key) >= 16

    monkeypatch.setenv("LLM_API_KEY", "sk-test-from-env")
    assert get_api_key() == "sk-test-from-env"