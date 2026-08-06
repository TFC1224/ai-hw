"""pytest entry-point for the end-to-end smoke test.

Run as:
    pytest -q tests/test_smoke_e2e.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.smoke_e2e import run_smoke  # noqa: E402


def test_smoke_e2e_pipeline():
    """End-to-end: 5 syslog lines -> 5 decisions -> 5 dispatched actions."""

    result = run_smoke()
    stats = result["stats"]
    assert stats["syslog_lines"] == 5
    assert stats["states_translated"] == 5
    assert stats["decisions_requested"] == 5
    assert stats["decisions_succeeded"] == 5
    assert stats["actions_dispatched"] == 5

    # All dispatched actions must be valid defender actions.
    valid = {
        "observe", "alert", "block", "isolate",
        "raise_threshold", "reassign_resources",
    }
    for action in result["dispatched_actions"]:
        assert action in valid, f"invalid action: {action}"

    # Rendered commands should at least reference the router.
    for cmd in result["rendered_commands"]:
        assert "ssh" in cmd or "monitor" in cmd or "logging" in cmd