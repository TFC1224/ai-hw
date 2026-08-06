"""Unit tests for the controller glue code."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from controller.action_dispatcher import (  # noqa: E402
    DispatchResult,
    DryRunBackend,
    make_backend,
)
from controller.config import (  # noqa: E402
    DEFAULT_TEMPLATES,
    DispatchContext,
    extract_first_ip,
    extract_two_ips,
)
from controller.syslog_tail import SyslogTail, batched  # noqa: E402


# ---------------------------------------------------------------------------
# Syslog tail
# ---------------------------------------------------------------------------


def test_syslog_tail_picks_up_appended_lines(tmp_path: Path):
    log_file = tmp_path / "test.log"
    log_file.write_text("line one\nline two\n", encoding="utf-8")
    tail = SyslogTail(log_file, poll_interval=0.1, from_beginning=True)
    assert tail.read_new_lines() == ["line one", "line two"]

    # Append new data
    with log_file.open("a", encoding="utf-8") as fh:
        fh.write("line three\n")
    assert tail.read_new_lines() == ["line three"]
    assert tail.read_new_lines() == []


def test_syslog_tail_handles_rotation(tmp_path: Path):
    log_file = tmp_path / "rotate.log"
    log_file.write_text("alpha\nbeta\n", encoding="utf-8")
    tail = SyslogTail(log_file, poll_interval=0.1, from_beginning=True)
    assert tail.read_new_lines() == ["alpha", "beta"]

    # Simulate rotation: truncate and rewrite.
    log_file.write_text("rotated\n", encoding="utf-8")
    new_lines = tail.read_new_lines()
    assert "rotated" in new_lines


def test_syslog_tail_missing_file_returns_empty(tmp_path: Path):
    tail = SyslogTail(tmp_path / "missing.log", poll_interval=0.1)
    assert tail.read_new_lines() == []


def test_batched_chunks_input():
    out = list(batched(["a", "b", "c", "d", "e"], n=2))
    assert out == [["a", "b"], ["c", "d"], ["e"]]


# ---------------------------------------------------------------------------
# IP extraction
# ---------------------------------------------------------------------------


def test_extract_first_ip_finds_ipv4():
    text = "ACL denied tcp 10.0.0.5(42321) -> 192.168.1.10(22)"
    assert extract_first_ip(text) == "10.0.0.5"


def test_extract_first_ip_returns_fallback():
    assert extract_first_ip("no ip here") == "0.0.0.0"


def test_extract_two_ips_returns_src_and_dst():
    text = "ACL denied tcp 10.0.0.5(42321) -> 192.168.1.10(22)"
    src, dst = extract_two_ips(text)
    assert src == "10.0.0.5"
    assert dst == "192.168.1.10"


def test_extract_two_ips_handles_single_ip():
    src, dst = extract_two_ips("only one ip 1.2.3.4 in this line")
    assert src == "1.2.3.4"
    assert dst == "0.0.0.0"


# ---------------------------------------------------------------------------
# Dispatcher (dry-run)
# ---------------------------------------------------------------------------


def test_dry_run_backend_renders_command():
    backend = DryRunBackend()
    ctx = DispatchContext(src_ip="10.0.0.5", dst_ip="192.168.1.10", acl=110)
    template = DEFAULT_TEMPLATES["block"]

    result = backend.dispatch("block", ctx, template)
    assert isinstance(result, DispatchResult)
    assert result.ok is True
    assert result.action == "block"
    assert "10.0.0.5" in result.rendered
    assert "192.168.1.10" not in result.rendered  # only src_ip is in block template
    assert backend.history[-1].rendered == result.rendered


def test_dry_run_backend_records_to_log(tmp_path: Path):
    log_path = tmp_path / "dispatch.log"
    backend = DryRunBackend(log_to=str(log_path))
    ctx = DispatchContext(src_ip="1.2.3.4")
    backend.dispatch("alert", ctx, DEFAULT_TEMPLATES["alert"])
    assert log_path.exists()
    contents = log_path.read_text(encoding="utf-8")
    assert "action=alert" in contents
    assert "ok=True" in contents


def test_make_backend_unknown_raises():
    with pytest.raises(ValueError):
        make_backend("bogus_backend")


def test_make_backend_dry_run_returns_dry_run():
    backend = make_backend("dry_run")
    assert isinstance(backend, DryRunBackend)


# ---------------------------------------------------------------------------
# Decision client — mocked via httpx.MockTransport
# ---------------------------------------------------------------------------


def test_controller_loop_iteration_handles_lines(tmp_path: Path):
    """Smoke-test the full iteration: write lines -> translate -> mock decide
    -> dispatch via dry-run backend."""

    # 1. write syslog
    syslog = tmp_path / "sys.log"
    syslog.write_text(
        "May 12 10:14:22 router1 PortScan from 10.0.0.5\n"
        "Snort: SQL Injection attempt 10.0.0.6\n",
        encoding="utf-8",
    )

    # 2. mock the decision engine HTTP endpoint
    import httpx

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={
            "defender_action": "block",
            "confidence": 0.9,
            "rationale": "test",
            "search_stats": {
                "nodes_visited": 10, "nodes_pruned": 2,
                "depth_reached": 3, "elapsed_sec": 0.01,
                "algorithm": "alpha_beta", "timeout_hit": False,
            },
        })

    transport = httpx.MockTransport(handler)
    mock_client = httpx.Client(transport=transport)

    from controller.main_loop import ControllerLoop
    from controller.action_dispatcher import DryRunBackend

    loop = ControllerLoop(
        syslog_path=str(syslog),
        decision_url="http://mock/decide",
        health_url="http://mock/health",
        translator_backend="regex",
        dispatch_backend_name="dry_run",
        poll_interval=0.05,
        batch_size=8,
        http_client=mock_client,
    )

    # Force tail to start at byte 0 so we re-read the file.
    loop.tail.reset()
    loop._iterate()

    assert loop.stats.syslog_lines == 2
    assert loop.stats.states_translated == 2
    assert loop.stats.decisions_requested == 2
    assert loop.stats.decisions_succeeded == 2
    assert loop.stats.actions_dispatched == 2

    backend = loop.backend
    assert isinstance(backend, DryRunBackend)
    assert len(backend.history) == 2
    assert all(r.ok for r in backend.history)


def test_controller_loop_handles_decision_engine_failure(tmp_path: Path):
    """When the decision engine is unreachable, the controller should log
    and continue (not crash)."""

    syslog = tmp_path / "sys.log"
    syslog.write_text("PortScan from 10.0.0.5\n", encoding="utf-8")

    import httpx

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "boom"})

    transport = httpx.MockTransport(handler)
    mock_client = httpx.Client(transport=transport)

    from controller.main_loop import ControllerLoop

    loop = ControllerLoop(
        syslog_path=str(syslog),
        decision_url="http://mock/decide",
        health_url="http://mock/health",
        translator_backend="regex",
        dispatch_backend_name="dry_run",
        poll_interval=0.05,
        http_client=mock_client,
    )
    loop.tail.reset()
    loop._iterate()

    assert loop.stats.decisions_failed == 1
    assert loop.stats.actions_dispatched == 0