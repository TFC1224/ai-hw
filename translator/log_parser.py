"""log_parser.py — translate raw syslog text into a 5-D `StateVector`.

Two backends are supported:

1. **LLM backend** (default) — calls the campus OpenAI-compatible gateway
   configured in `prompts.py`. This is the production path.
2. **Regex backend** — a deterministic, offline-only fallback that scans the
   syslog for attack-type keywords (PortScan / Exploit / DoS / Exfil). It
   returns a conservative state vector that matches the LLM style as
   closely as possible.

The decision of which backend to use is controlled by:

- The environment variable ``TRANSLATOR_BACKEND`` (values: ``llm`` or
  ``regex``). Default: ``regex`` — this lets the rest of the pipeline run
  end-to-end without an API key. Set ``TRANSLATOR_BACKEND=llm`` to use
  the LLM.

- The CLI flag ``--backend`` in the ``translate`` subcommand.

CLI usage:
    python -m translator.log_parser --input simulation_env/sample_syslog.log
    python -m translator.log_parser --line "<one syslog line>"
    python -m translator.log_parser --demo
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

# Ensure the repo root is on sys.path so we can import sibling packages
# without installing the project.
_THIS_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _THIS_DIR.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from translator.prompts import (  # noqa: E402
    DEFAULT_API_KEY_ENV,
    DEFAULT_BASE_URL,
    DEFAULT_MAX_TOKENS,
    DEFAULT_MODEL,
    DEFAULT_TIMEOUT,
    SYSTEM_PROMPT,
    build_user_message,
    get_api_key,
)
from translator.schemas import (  # noqa: E402
    BASELINE_STATE,
    BUDGET_MAX,
    BUDGET_MIN,
    PHASE_MAX,
    PHASE_MIN,
    PROB_MAX,
    PROB_MIN,
    StateVector,
)


# ---------------------------------------------------------------------------
# Regex backend — keyword-based, deterministic.
# ---------------------------------------------------------------------------

# Each pattern is (compiled_regex, phase, detection_prob_hint).
# Order matters: the *first* match wins.
_KEYWORD_PATTERNS: List[Tuple[re.Pattern, int, float]] = [
    (re.compile(r"\b(botnet|exfil|c2\s*beacon|outgoing.*base64.*http)\b", re.I), 3, 0.80),
    (re.compile(r"\b(privilege.*escal|infiltration|rootkit)\b", re.I), 2, 0.70),
    (re.compile(r"\b(ddos|dos\s*(hulk|slowloris|goldeneye)|syn\s*flood|udp\s*flood)\b", re.I), 1, 0.55),
    (re.compile(r"\b(sql\s*injection|xss|web\s*attack|brute.*force|patator)\b", re.I), 1, 0.65),
    (re.compile(r"\b(exploit|heartbleed|buffer\s*overflow)\b", re.I), 1, 0.60),
    (re.compile(r"\b(portscan|port\s*scan|probe|nmap|satan)\b", re.I), 0, 0.50),
]

# Penalty / reward deltas applied to the baseline state depending on how
# alarming the line looks.
_SEVERITY_DELTAS = {
    "denied": -0.05,                # ACL denied something — small win for us
    "blocked": -0.10,
    "critical": +0.20,
    "alert": +0.05,
}


def parse_with_regex(syslog_text: str) -> StateVector:
    """Deterministic keyword-based parser. No network calls."""

    text = syslog_text.strip()
    if not text:
        return StateVector(
            phase=BASELINE_STATE.phase,
            alerts=BASELINE_STATE.alerts,
            defender_budget=BASELINE_STATE.defender_budget,
            attacker_budget=BASELINE_STATE.attacker_budget,
            detection_prob=BASELINE_STATE.detection_prob,
            source="regex:keyword",
            raw_excerpt="",
        )

    phase = 0
    detection_prob = 0.23
    for pattern, ph, prob in _KEYWORD_PATTERNS:
        if pattern.search(text):
            phase = ph
            detection_prob = prob
            break

    # Estimate "alert count" by counting denied/blocked mentions in this
    # single line — works well because syslog usually carries the count.
    m = re.search(r"(\d+)\s*packet", text, re.I)
    if m:
        alerts = max(1, int(m.group(1)))
    else:
        alerts = 1 if phase > 0 else 0

    # Penalize defender_budget based on severity keywords.
    budget_penalty = sum(
        delta for kw, delta in _SEVERITY_DELTAS.items() if re.search(rf"\b{kw}\b", text, re.I)
    )
    defender_budget = max(BUDGET_MIN, min(BUDGET_MAX, 10.0 + budget_penalty))

    # Attacker_budget drops slightly as the engagement progresses.
    attacker_budget = max(BUDGET_MIN, 10.0 - phase * 1.5 - 0.5 * alerts)

    return StateVector(
        phase=phase,
        alerts=alerts,
        defender_budget=defender_budget,
        attacker_budget=attacker_budget,
        detection_prob=detection_prob,
        source="regex:keyword",
        raw_excerpt=text[:200],
    ).clamp()


# ---------------------------------------------------------------------------
# LLM backend — calls the campus gateway.
# ---------------------------------------------------------------------------


def _openai_client():
    """Lazy-import openai and build the client (mirrors experiments/llm_prior/client.py)."""

    try:
        import openai  # noqa: WPS433 (intentional late import)
    except ImportError as exc:
        raise RuntimeError(
            "openai package is required for the LLM backend. "
            "Install it via: pip install -r requirements-system.txt"
        ) from exc

    api_key = os.environ.get(DEFAULT_API_KEY_ENV) or get_api_key()
    base_url = os.environ.get("TRANSLATOR_BASE_URL", DEFAULT_BASE_URL)
    if not api_key:
        raise RuntimeError(
            f"environment variable {DEFAULT_API_KEY_ENV} is not set; "
            "cannot call the LLM backend"
        )
    return openai.OpenAI(api_key=api_key, base_url=base_url, timeout=DEFAULT_TIMEOUT)


def _extract_json(text: str) -> Dict[str, Any]:
    """Strip markdown fences / <think> blocks and load JSON."""

    content = text.strip()
    if content.startswith("```"):
        lines = content.splitlines()
        content = "\n".join(lines[1:-1] if lines and lines[-1].startswith("```") else lines[1:])

    # Qwen3-style <think>...</think> handling (mirror experiments/llm_prior/client.py).
    if "<think>" in content:
        end_tag = content.find("</think>")
        if end_tag != -1:
            content = content[end_tag + len("</think>"):].strip()
        else:
            brace_idx = content.rfind("{")
            if brace_idx != -1:
                content = content[brace_idx:].strip()

    return json.loads(content)


def parse_with_llm(
    syslog_text: str,
    model: str = DEFAULT_MODEL,
    max_retries: int = 2,
) -> StateVector:
    """Call the campus LLM gateway to parse a syslog line into a StateVector."""

    client = _openai_client()
    user_msg = build_user_message(syslog_text)

    last_error: Optional[BaseException] = None
    for attempt in range(max_retries + 1):
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_msg},
                ],
                temperature=0.2,
                max_tokens=DEFAULT_MAX_TOKENS,
            )
            content = response.choices[0].message.content or ""
            data = _extract_json(content)
            return StateVector(
                phase=int(data.get("phase", 0)),
                alerts=int(data.get("alerts", 0)),
                defender_budget=float(data.get("defender_budget", 10.0)),
                attacker_budget=float(data.get("attacker_budget", 10.0)),
                detection_prob=float(data.get("detection_prob", 0.23)),
                source=f"llm:{model}",
                raw_excerpt=syslog_text[:200],
            ).clamp()
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            time.sleep(2 ** attempt)

    # Fall back to regex on any failure — never break the pipeline.
    print(f"[translator] LLM call failed ({last_error!r}); falling back to regex",
          file=sys.stderr)
    fallback = parse_with_regex(syslog_text)
    fallback.source = "regex:fallback"
    return fallback


# ---------------------------------------------------------------------------
# Public dispatch
# ---------------------------------------------------------------------------


def parse_one(syslog_text: str, backend: Optional[str] = None) -> StateVector:
    """Parse a single syslog line. ``backend`` defaults to env or regex."""

    chosen = (backend or os.environ.get("TRANSLATOR_BACKEND", "regex")).lower()
    if chosen == "llm":
        return parse_with_llm(syslog_text)
    return parse_with_regex(syslog_text)


def parse_batch(lines: Iterable[str], backend: Optional[str] = None) -> List[StateVector]:
    """Parse multiple syslog lines into a list of StateVectors.

    The list is in the same order as the input. Empty lines are skipped.
    """

    out: List[StateVector] = []
    for line in lines:
        if not line or not line.strip():
            continue
        out.append(parse_one(line, backend=backend))
    return out


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _read_lines(source: Optional[str]) -> Iterable[str]:
    """Yield syslog lines from a file or stdin."""

    if source is None or source == "-":
        for line in sys.stdin:
            yield line
        return
    path = Path(source)
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            yield line


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Translate syslog lines into 5-D state vectors.",
    )
    parser.add_argument("--input", "-i", help="Path to syslog file (default: stdin)")
    parser.add_argument("--line", help="Parse a single syslog line and exit")
    parser.add_argument("--backend", choices=("llm", "regex"),
                        default=os.environ.get("TRANSLATOR_BACKEND", "regex"))
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--demo", action="store_true",
                        help="Run on the bundled sample_syslog.log")
    parser.add_argument("--json", action="store_true",
                        help="Emit one JSON object per line (NDJSON)")
    args = parser.parse_args(argv)

    if args.demo:
        sample = _REPO_ROOT / "simulation_env" / "sample_syslog.log"
        if not sample.exists():
            print(f"[translator] demo file missing: {sample}", file=sys.stderr)
            return 1
        lines = list(_read_lines(str(sample)))
    elif args.line is not None:
        lines = [args.line]
    else:
        lines = list(_read_lines(args.input))

    if not lines:
        print("[translator] no input lines provided", file=sys.stderr)
        return 1

    for raw in lines:
        if not raw.strip():
            continue
        vec = parse_one(raw, backend=args.backend)
        vec = vec.clamp()
        if args.json:
            print(json.dumps(vec.to_dict(include_meta=True), ensure_ascii=False))
        else:
            print(
                f"phase={vec.phase:<2} alerts={vec.alerts:<3} "
                f"def={vec.defender_budget:>4.1f} atk={vec.attacker_budget:>4.1f} "
                f"p={vec.detection_prob:>4.2f}  src={vec.source}  "
                f"<={vec.raw_excerpt[:60]}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())