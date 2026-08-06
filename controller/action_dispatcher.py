"""action_dispatcher.py — turn a defender action into a router CLI command.

The dispatcher is intentionally pluggable. Two concrete backends ship in
the box:

* ``DryRunBackend`` — prints the rendered command to stdout. Used for
  development, tests, and the `make demo` end-to-end smoke test.

* ``CLISubprocessBackend`` — invokes the rendered command via ``subprocess``
  with a hard timeout. This is what you'd use in a lab where the router
  is reachable over SSH.

The controller only talks to the abstract ``DispatchBackend`` protocol,
so swapping in a REST API or NETCONF client later is a one-liner.
"""

from __future__ import annotations

import logging
import shlex
import subprocess
import time
from dataclasses import dataclass
from typing import Dict, Optional, Protocol

from .config import (
    DEFAULT_SSH_KEY,
    DEFAULT_TEMPLATES,
    DEFAULT_ROUTER_HOST,
    DEFAULT_ROUTER_USER,
    ActionTemplate,
    DispatchContext,
)


log = logging.getLogger("controller.dispatcher")


# ---------------------------------------------------------------------------
# Result of a dispatch attempt
# ---------------------------------------------------------------------------


@dataclass
class DispatchResult:
    """Outcome of a single dispatch."""

    action: str
    rendered: str
    ok: bool
    error: Optional[str] = None
    elapsed_sec: float = 0.0
    backend: str = ""


# ---------------------------------------------------------------------------
# Abstract protocol
# ---------------------------------------------------------------------------


class DispatchBackend(Protocol):
    """Anything that can execute a defender action."""

    name: str

    def dispatch(
        self,
        action: str,
        context: DispatchContext,
        template: ActionTemplate,
    ) -> DispatchResult: ...


# ---------------------------------------------------------------------------
# Dry-run backend — for development / tests
# ---------------------------------------------------------------------------


class DryRunBackend:
    """Print the rendered command and return success without executing it."""

    name = "dry_run"

    def __init__(self, log_to: Optional[str] = None) -> None:
        self._history: list[DispatchResult] = []
        self._log_path = log_to

    @property
    def history(self) -> list[DispatchResult]:
        return list(self._history)

    def dispatch(
        self,
        action: str,
        context: DispatchContext,
        template: ActionTemplate,
    ) -> DispatchResult:
        start = time.perf_counter()
        rendered = self._render(template, context)
        msg = f"[dry_run] action={action} cmd={rendered}"
        log.info(msg)
        print(msg, flush=True)

        result = DispatchResult(
            action=action,
            rendered=rendered,
            ok=True,
            elapsed_sec=time.perf_counter() - start,
            backend=self.name,
        )
        self._history.append(result)

        if self._log_path:
            self._append_to_log(result)
        return result

    # ------------------------------------------------------------------

    @staticmethod
    def _render(template: ActionTemplate, context: DispatchContext) -> str:
        try:
            return template.template.format(**context.as_dict())
        except KeyError as exc:
            return f"<render-error: missing {exc.args[0]}>"

    def _append_to_log(self, result: DispatchResult) -> None:
        try:
            with open(self._log_path, "a", encoding="utf-8") as fh:
                fh.write(
                    f"{time.strftime('%Y-%m-%dT%H:%M:%S')} "
                    f"action={result.action} ok={result.ok} cmd={result.rendered}\n"
                )
        except OSError as exc:
            log.warning("could not write dispatch log: %s", exc)


# ---------------------------------------------------------------------------
# CLI subprocess backend — invokes the rendered command
# ---------------------------------------------------------------------------


class CLISubprocessBackend:
    """Render the template and execute via subprocess.run."""

    name = "cli_subprocess"

    def __init__(self, timeout_sec: float = 5.0, dry_run_on_error: bool = False) -> None:
        self.timeout_sec = timeout_sec
        self.dry_run_on_error = dry_run_on_error

    def dispatch(
        self,
        action: str,
        context: DispatchContext,
        template: ActionTemplate,
    ) -> DispatchResult:
        rendered = template.template.format(**context.as_dict())
        log.info("[cli] action=%s cmd=%s", action, rendered)
        start = time.perf_counter()

        try:
            completed = subprocess.run(
                rendered,
                shell=True,
                capture_output=True,
                text=True,
                timeout=self.timeout_sec,
                check=False,
            )
            elapsed = time.perf_counter() - start
            ok = completed.returncode == 0
            err = None if ok else (
                f"exit={completed.returncode} stderr={completed.stderr.strip()[:300]}"
            )
            return DispatchResult(
                action=action,
                rendered=rendered,
                ok=ok,
                error=err,
                elapsed_sec=elapsed,
                backend=self.name,
            )
        except subprocess.TimeoutExpired as exc:
            return DispatchResult(
                action=action,
                rendered=rendered,
                ok=False,
                error=f"timeout after {self.timeout_sec}s",
                elapsed_sec=time.perf_counter() - start,
                backend=self.name,
            )
        except Exception as exc:  # noqa: BLE001
            log.exception("dispatcher failed")
            return DispatchResult(
                action=action,
                rendered=rendered,
                ok=False,
                error=f"exception: {exc!r}",
                elapsed_sec=time.perf_counter() - start,
                backend=self.name,
            )


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------


def make_backend(name: str, **kwargs) -> DispatchBackend:
    name = (name or "dry_run").lower()
    if name in ("dry_run", "dry", "noop"):
        return DryRunBackend(**kwargs)
    if name in ("cli", "subprocess", "cli_subprocess"):
        return CLISubprocessBackend(**kwargs)
    raise ValueError(
        f"unknown dispatch backend: {name!r} "
        "(expected 'dry_run' or 'cli_subprocess')"
    )


__all__ = [
    "DispatchBackend",
    "DispatchResult",
    "DryRunBackend",
    "CLISubprocessBackend",
    "make_backend",
]