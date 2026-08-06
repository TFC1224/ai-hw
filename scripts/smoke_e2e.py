"""End-to-end smoke test for the ai-MCTS system pipeline.

What this verifies (in a single process, no Docker required):

1. Start the decision engine via FastAPI's TestClient (in-process).
2. Write 5 representative syslog lines to a temp file.
3. Run the controller against the engine + the file.
4. Assert that every line produced a decision AND a dispatch.

Run:
    python -m scripts.smoke_e2e
or
    pytest -q tests/test_smoke_e2e.py
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import httpx

# Make repo root importable regardless of cwd.
_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))


SAMPLE_LINES = [
    "May 12 10:14:22 router1 %SEC-6-IPACCESSLOGP: list 100 denied tcp 10.0.0.5(42321) -> 192.168.1.10(22), 1 packet",
    "May 12 10:14:35 router1 Snort: [1:2014123:4] ET EXPLOIT SQL Injection attempt src=10.0.0.5 dst=192.168.1.20",
    "May 12 10:14:58 router1 %SEC-4-LOGGING: TCP SYN flood from 10.0.0.7",
    "May 12 10:15:02 router1 Snort: [1:2017001:3] ET TROJAN Botnet C2 beacon 192.168.1.50 -> 198.51.100.99",
    "May 12 10:15:08 router1 %SEC-6-IPACCESSLOGP: list 110 permitted tcp 10.0.0.20(443) -> 192.168.1.100(443)",
]


def run_smoke() -> dict:
    """Run the smoke test, returning a dict of stats."""

    from decision_engine.app import app
    from controller.main_loop import ControllerLoop
    from controller.action_dispatcher import DryRunBackend

    # 1. Build an in-process engine + a sync MockTransport that forwards
    #    every request to the FastAPI app via TestClient. This avoids
    #    httpx.ASGITransport's async-only API on 0.28+.
    from fastapi.testclient import TestClient
    _engine_client = TestClient(app)

    def _forward(request: httpx.Request) -> httpx.Response:
        # Re-emit the request through TestClient (which uses WSGI/ASGI
        # sync bridging internally) so the controller can hit the real
        # /decide endpoint without binding a socket.
        method = request.method
        path = request.url.path
        headers = dict(request.headers)

        if request.content:
            import json as _json
            try:
                payload = _json.loads(request.content or b"{}")
            except Exception:
                payload = None
        else:
            payload = None

        if method == "GET":
            r = _engine_client.get(path, headers=headers)
        else:
            r = _engine_client.post(path, json=payload, headers=headers)
        return httpx.Response(r.status_code, json=r.json())

    mock_client = httpx.Client(transport=httpx.MockTransport(_forward))

    # 2. Write 5 sample syslog lines to a temp file.
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".log", delete=False, encoding="utf-8",
    ) as fh:
        for line in SAMPLE_LINES:
            fh.write(line + "\n")
        syslog_path = fh.name

    dispatch_log = syslog_path + ".dispatch.log"

    # 3. Run the controller end-to-end.
    loop = ControllerLoop(
        syslog_path=syslog_path,
        decision_url="http://engine/decide",
        health_url="http://engine/health",
        translator_backend="regex",
        dispatch_backend_name="dry_run",
        poll_interval=0.1,
        dispatch_log=dispatch_log,
        http_client=mock_client,
    )
    # Re-read the file from the top — otherwise the tail starts at EOF
    # and never picks up the lines we just wrote.
    loop.tail.reset()
    loop.run(max_iterations=2)

    # 4. Verify
    stats = loop.stats.as_dict()
    backend = loop.backend
    assert isinstance(backend, DryRunBackend)

    return {
        "stats": stats,
        "syslog_path": syslog_path,
        "dispatch_log": dispatch_log,
        "dispatched_actions": [r.action for r in backend.history],
        "rendered_commands": [r.rendered for r in backend.history],
    }


def main() -> int:
    print("=" * 60)
    print("ai-MCTS end-to-end smoke test")
    print("=" * 60)

    result = run_smoke()
    stats = result["stats"]

    print()
    print(f"Syslog lines processed:      {stats['syslog_lines']}")
    print(f"States translated:          {stats['states_translated']}")
    print(f"Decisions requested:        {stats['decisions_requested']}")
    print(f"Decisions succeeded:        {stats['decisions_succeeded']}")
    print(f"Actions dispatched:         {stats['actions_dispatched']}")
    print()

    print("Dispatched actions:")
    for i, action in enumerate(result["dispatched_actions"], 1):
        print(f"  {i}. {action}")
    print()
    print("Rendered commands (dry-run):")
    for i, cmd in enumerate(result["rendered_commands"], 1):
        print(f"  {i}. {cmd}")
    print()
    print("Dispatch log:", result["dispatch_log"])
    if os.path.exists(result["dispatch_log"]):
        print("-" * 60)
        print(Path(result["dispatch_log"]).read_text(encoding="utf-8"))

    # Hard assertions — fail loudly if the pipeline dropped a line.
    assert stats["syslog_lines"] == len(SAMPLE_LINES), "did not read all sample lines"
    assert stats["decisions_succeeded"] == len(SAMPLE_LINES), "did not decide on every line"
    assert stats["actions_dispatched"] == len(SAMPLE_LINES), "did not dispatch on every line"

    print("=" * 60)
    print("SMOKE TEST PASSED")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())