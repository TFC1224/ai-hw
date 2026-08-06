"""main_loop.py — the controller's main orchestration loop.

End-to-end data flow per iteration:

    syslog_tail        →    new syslog lines
        ↓
    translator.log_parser.parse_batch
        ↓
    5-D StateVector
        ↓
    httpx POST /decide  →  decision engine (decision_engine.app:app)
        ↓
    DecideResponse.defender_action
        ↓
    action_dispatcher.dispatch(action, context)
        ↓
    CLI command sent to (virtual) router

The loop is interruptible via SIGINT (Ctrl+C). On exit it prints a short
summary of how many lines it processed and how many actions it dispatched.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import signal
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import List, Optional

# Ensure repo root is on sys.path so we can import sibling packages.
_THIS_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _THIS_DIR.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import httpx  # noqa: E402

from controller.action_dispatcher import (  # noqa: E402
    DispatchResult,
    DryRunBackend,
    make_backend,
)
from controller.config import (  # noqa: E402
    DEFAULT_BATCH_SIZE,
    DEFAULT_DECISION_URL,
    DEFAULT_DISPATCH_BACKEND,
    DEFAULT_HEALTH_URL,
    DEFAULT_POLL_INTERVAL,
    DEFAULT_SYSLOG_PATH,
    DEFAULT_TEMPLATES,
    DEFAULT_TRANSLATOR_BACKEND,
    DispatchContext,
    extract_two_ips,
)
from controller.syslog_tail import SyslogTail, batched  # noqa: E402
from translator.log_parser import parse_batch  # noqa: E402
from translator.schemas import StateVector  # noqa: E402


log = logging.getLogger("controller.main")


# ---------------------------------------------------------------------------
# Loop statistics
# ---------------------------------------------------------------------------


@dataclass
class LoopStats:
    """Running totals for one controller session."""

    iterations: int = 0
    syslog_lines: int = 0
    states_translated: int = 0
    decisions_requested: int = 0
    decisions_succeeded: int = 0
    decisions_failed: int = 0
    actions_dispatched: int = 0
    started_at: float = field(default_factory=time.time)

    def as_dict(self) -> dict:
        d = asdict(self)
        d["started_at"] = time.strftime(
            "%Y-%m-%dT%H:%M:%S", time.localtime(self.started_at),
        )
        d["uptime_sec"] = time.time() - self.started_at
        return d


# ---------------------------------------------------------------------------
# Decision client — wraps httpx with retry + JSON encoding
# ---------------------------------------------------------------------------


class DecisionClient:
    """Thin client over the decision engine HTTP API."""

    def __init__(
        self,
        base_url: str = DEFAULT_DECISION_URL,
        health_url: str = DEFAULT_HEALTH_URL,
        timeout_sec: float = 5.0,
        client: Optional["httpx.Client"] = None,
    ) -> None:
        self.base_url = base_url
        self.health_url = health_url
        self.timeout_sec = timeout_sec
        self._client = client if client is not None else httpx.Client(timeout=timeout_sec)
        self._owns_client = client is None

    def health(self) -> dict:
        resp = self._client.get(self.health_url)
        resp.raise_for_status()
        return resp.json()

    def decide(self, state: StateVector, context: Optional[dict] = None) -> dict:
        body = state.to_request_body()
        if context:
            body["context"] = context
        resp = self._client.post(self.base_url, json=body)
        resp.raise_for_status()
        return resp.json()

    def close(self) -> None:
        if self._owns_client:
            self._client.close()


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------


class ControllerLoop:
    """Glues the four subsystems together and runs forever (or until SIGINT)."""

    def __init__(
        self,
        syslog_path: str = DEFAULT_SYSLOG_PATH,
        decision_url: str = DEFAULT_DECISION_URL,
        health_url: str = DEFAULT_HEALTH_URL,
        translator_backend: str = DEFAULT_TRANSLATOR_BACKEND,
        dispatch_backend_name: str = DEFAULT_DISPATCH_BACKEND,
        poll_interval: float = DEFAULT_POLL_INTERVAL,
        batch_size: int = DEFAULT_BATCH_SIZE,
        dispatch_log: Optional[str] = None,
        http_client: Optional["httpx.Client"] = None,
    ) -> None:
        self.tail = SyslogTail(syslog_path, poll_interval=poll_interval)
        self.client = DecisionClient(
            base_url=decision_url,
            health_url=health_url,
            client=http_client,
        )
        self.translator_backend = translator_backend
        self.dispatch_backend_name = dispatch_backend_name
        self.batch_size = batch_size
        self.dispatch_log = dispatch_log
        self.stats = LoopStats()

        # Build the dispatcher backend. DryRun gets the log-to-file kwarg.
        if dispatch_backend_name in ("dry_run", "dry", "noop") and dispatch_log:
            self.backend = make_backend(dispatch_backend_name, log_to=dispatch_log)
        else:
            self.backend = make_backend(dispatch_backend_name)

        self._stop = False

    # ------------------------------------------------------------------

    def stop(self) -> None:
        self._stop = True

    def run(self, max_iterations: Optional[int] = None) -> LoopStats:
        """Run the loop. Returns the final stats."""

        signal.signal(signal.SIGINT, lambda *_: self.stop())
        signal.signal(signal.SIGTERM, lambda *_: self.stop())

        log.info(
            "controller started: syslog=%s decision=%s backend=%s",
            self.tail.path, self.client.base_url, self.dispatch_backend_name,
        )

        try:
            self._warmup_health_check()
            iteration = 0
            while not self._stop:
                iteration += 1
                if max_iterations is not None and iteration > max_iterations:
                    break
                self._iterate()
                time.sleep(self.tail.poll_interval)
        finally:
            self.client.close()

        log.info("controller stopped: %s", self.stats.as_dict())
        return self.stats

    # ------------------------------------------------------------------
    # Iteration steps
    # ------------------------------------------------------------------

    def _warmup_health_check(self) -> None:
        try:
            h = self.client.health()
            log.info("decision engine healthy: %s", h)
        except Exception as exc:  # noqa: BLE001
            log.warning(
                "decision engine not reachable at startup (%s); "
                "will keep retrying per iteration.", exc,
            )

    def _iterate(self) -> None:
        self.stats.iterations += 1

        new_lines = self.tail.read_new_lines()
        if not new_lines:
            return

        self.stats.syslog_lines += len(new_lines)

        # Translate
        states = parse_batch(new_lines, backend=self.translator_backend)
        self.stats.states_translated += len(states)

        if not states:
            return

        # Decide + dispatch (in arrival order)
        for batch in batched([s.raw_excerpt for s in states], self.batch_size):
            for state in states:
                self._handle_one(state)

    def _handle_one(self, state: StateVector) -> None:
        # Build the dispatch context from the syslog line.
        src_ip, dst_ip = extract_two_ips(state.raw_excerpt)
        ctx = DispatchContext(
            src_ip=src_ip,
            dst_ip=dst_ip,
            state_json=json.dumps(state.to_request_body(), ensure_ascii=False),
        )

        # Query the decision engine.
        self.stats.decisions_requested += 1
        try:
            decision = self.client.decide(
                state, context={"src_ip": src_ip, "dst_ip": dst_ip},
            )
            self.stats.decisions_succeeded += 1
        except Exception as exc:  # noqa: BLE001
            self.stats.decisions_failed += 1
            log.warning("decide() failed: %s", exc)
            return

        action = decision.get("defender_action", "observe")
        template = DEFAULT_TEMPLATES.get(action)
        if template is None:
            log.warning("unknown action %s; skipping dispatch", action)
            return

        result: DispatchResult = self.backend.dispatch(action, ctx, template)
        self.stats.actions_dispatched += 1
        log.info(
            "action=%s ok=%s elapsed=%.3fs rationale=%s",
            result.action, result.ok, result.elapsed_sec,
            decision.get("rationale", ""),
        )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="ai-MCTS controller main loop")
    p.add_argument("--syslog", default=DEFAULT_SYSLOG_PATH,
                   help="Path to the syslog file to tail.")
    p.add_argument("--decision-url", default=DEFAULT_DECISION_URL,
                   help="URL of the decision engine /decide endpoint.")
    p.add_argument("--health-url", default=DEFAULT_HEALTH_URL,
                   help="URL of the decision engine /health endpoint.")
    p.add_argument("--translator-backend", default=DEFAULT_TRANSLATOR_BACKEND,
                   choices=("llm", "regex"))
    p.add_argument("--dispatch-backend", default=DEFAULT_DISPATCH_BACKEND,
                   help="'dry_run' (default) or 'cli_subprocess'.")
    p.add_argument("--poll-interval", type=float, default=DEFAULT_POLL_INTERVAL)
    p.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    p.add_argument("--dispatch-log", default=None,
                   help="If set, the dry-run backend writes each command to this file.")
    p.add_argument("--max-iterations", type=int, default=None,
                   help="Stop after this many iterations (for smoke tests).")
    p.add_argument("--once", action="store_true",
                   help="Process whatever is already in the syslog, then exit.")
    p.add_argument("--log-level", default="INFO",
                   choices=("DEBUG", "INFO", "WARNING", "ERROR"))
    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    loop = ControllerLoop(
        syslog_path=args.syslog,
        decision_url=args.decision_url,
        health_url=args.health_url,
        translator_backend=args.translator_backend,
        dispatch_backend_name=args.dispatch_backend,
        poll_interval=args.poll_interval,
        batch_size=args.batch_size,
        dispatch_log=args.dispatch_log,
    )

    if args.once:
        # Read existing content once, then exit.
        loop.tail.reset()
        loop._iterate()
        print(json.dumps(loop.stats.as_dict(), indent=2))
        return 0

    loop.run(max_iterations=args.max_iterations)
    print(json.dumps(loop.stats.as_dict(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())