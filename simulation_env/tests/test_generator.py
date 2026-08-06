"""Tests for simulation_env.syslog_generator."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from simulation_env.syslog_generator import (  # noqa: E402
    _pick_phase,
    _render_template,
    make_event,
    run,
)


_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")


def test_render_template_substitutes_placeholders():
    line = _render_template("src={src} dst={dst} acl={acl} pkts={pkts}")
    assert "src=" in line and "dst=" in line
    assert "acl=" in line
    assert "pkts=" in line
    # IPs and pkts are filled in (no leftover placeholders)
    assert "{" not in line and "}" not in line


def test_pick_phase_returns_int_in_range():
    for _ in range(50):
        assert _pick_phase() in (0, 1, 2, 3)


def test_make_event_produces_nonempty_line():
    for _ in range(20):
        line = make_event()
        assert isinstance(line, str)
        assert line.strip() != ""


def test_make_event_includes_timestamp_and_host():
    line = make_event()
    # "May 12 10:14:22 <host> ..." style
    parts = line.split(maxsplit=4)
    assert len(parts) >= 4


def test_run_writes_lines_to_file(tmp_path: Path):
    out = tmp_path / "events.log"
    rc = run(out, interval=0.01, max_events=5, append=False)
    assert rc == 0
    contents = out.read_text(encoding="utf-8")
    lines = [ln for ln in contents.splitlines() if ln.strip()]
    assert len(lines) == 5


def test_run_appends_when_requested(tmp_path: Path):
    out = tmp_path / "events.log"
    out.write_text("existing\n", encoding="utf-8")
    run(out, interval=0.01, max_events=3, append=True)
    contents = out.read_text(encoding="utf-8")
    assert contents.startswith("existing\n")
    lines = [ln for ln in contents.splitlines() if ln.strip()]
    assert len(lines) == 4  # 1 existing + 3 new


def test_sample_syslog_exists():
    sample = _REPO_ROOT / "simulation_env" / "sample_syslog.log"
    assert sample.exists()
    contents = sample.read_text(encoding="utf-8")
    lines = [ln for ln in contents.splitlines() if ln.strip()]
    assert len(lines) >= 5
    # All lines should contain at least one IPv4 address.
    for line in lines:
        assert _IPV4_RE.search(line), f"no IP found in: {line}"