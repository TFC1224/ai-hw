"""syslog_generator.py — synthetic syslog producer for end-to-end testing.

When you do NOT have a real Cisco Packet Tracer lab handy, this script
emulates one: it appends syslog lines to a file at a configurable rate.
The controller tails that file via `controller.syslog_tail.SyslogTail`.

Usage:
    python -m simulation_env.syslog_generator \\
        --output simulation_env/syslog_stream.log \\
        --interval 1.5 \\
        --max-events 50
"""

from __future__ import annotations

import argparse
import os
import random
import sys
import time
from pathlib import Path
from typing import List


# Repository root (so the script can be invoked from anywhere)
_REPO_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Syslog templates — based on real CIC-IDS2017 / Suricata / Snort shapes
# ---------------------------------------------------------------------------

_SOURCES = ["router1", "router2", "edge-fw", "siem"]

_PORT_SCAN_LINES = [
    "%SEC-6-IPACCESSLOGP: list {acl} denied tcp {src}({sport}) -> {dst}(22), 1 packet",
    "Suricata: [1:2009582:3] ET SCAN Nmap Scripting Engine {src} -> {dst}",
    "Snort: [1:1:1] PortScan detected from {src} targeting {dst}",
]

_EXPLOIT_LINES = [
    "Snort: [1:2014123:4] ET EXPLOIT SQL Injection attempt src={src} dst={dst}",
    "Snort: [1:2014567:6] ET WEB_SERVER SQL Injection {dst}",
    "Suricata: [1:2020486:4] ET ATTACK_RESPONSE Sql injection {src} -> {dst}",
]

_DOS_LINES = [
    "Suricata: [1:2019419:5] ET DOS DNS query flood src={src}",
    "Snort: [1:1000001:1] DDoS attack detected from {src}, {pkts} packets/sec",
    "%SEC-4-LOGGING: TCP SYN flood from {src}",
]

_EXFIL_LINES = [
    "Suricata: [1:2024890:6] ET POLICY Outgoing Basic Auth Base64 HTTP Password src={dst} dst={c2}",
    "Snort: [1:2017001:3] ET TROJAN Botnet C2 beacon {dst} -> {c2}",
    "%SEC-6-IPACCESSLOGP: list {acl} permitted tcp {src}(443) -> {c2}(443) [large transfer]",
]

_BENIGN_LINES = [
    "%SEC-6-IPACCESSLOGP: list {acl} permitted tcp {src}(443) -> {dst}(443)",
    "%SYS-5-CONFIG_I: configured from console by admin",
    "%SEC-6-IPACCESSLOGP: list {acl} permitted icmp {src} -> {dst} 0 0",
]


_PHASE_TEMPLATES = {
    0: ("PortScan", _PORT_SCAN_LINES),
    1: ("Exploit",  _EXPLOIT_LINES),
    2: ("DoS",      _DOS_LINES),
    3: ("Exfil",    _EXFIL_LINES),
}


def _random_ip() -> str:
    """Return a random RFC1918-ish source IP."""

    return f"{random.choice([10, 172, 192])}.{random.randint(0, 255)}.{random.randint(0, 255)}.{random.randint(2, 250)}"


def _pick_phase() -> int:
    """Sample a phase weighted by the CIC-IDS2017 distribution."""

    weights = [(0, 0.10), (1, 0.55), (2, 0.25), (3, 0.10)]
    r = random.random()
    cumulative = 0.0
    for phase, weight in weights:
        cumulative += weight
        if r <= cumulative:
            return phase
    return 1


def _render_template(template: str) -> str:
    src = _random_ip()
    dst = f"192.168.1.{random.randint(2, 250)}"
    c2 = f"198.51.100.{random.randint(2, 250)}"
    sport = random.randint(1024, 65535)
    pkts = random.choice([100, 500, 5000, 50000])
    acl = random.choice([100, 110, 120])
    return template.format(src=src, dst=dst, c2=c2, sport=sport, pkts=pkts, acl=acl)


def make_event() -> str:
    """Produce a single syslog line."""

    if random.random() < 0.20:
        # benign background traffic
        line = _render_template(random.choice(_BENIGN_LINES))
    else:
        phase = _pick_phase()
        name, templates = _PHASE_TEMPLATES[phase]
        line = _render_template(random.choice(templates))

    timestamp = time.strftime("%b %d %H:%M:%S", time.localtime())
    host = random.choice(_SOURCES)
    return f"{timestamp} {host} {line}"


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------


def _ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def run(
    output: Path,
    interval: float,
    max_events: int,
    append: bool,
) -> int:
    """Append synthetic syslog lines to ``output`` until ``max_events``."""

    _ensure_parent(output)
    mode = "a" if append else "w"
    written = 0
    print(f"[generator] writing to {output} (mode={mode})", flush=True)
    with output.open(mode, encoding="utf-8") as fh:
        if not append:
            fh.write("")
        while written < max_events:
            line = make_event()
            fh.write(line + "\n")
            fh.flush()
            written += 1
            if written % 5 == 0:
                print(f"[generator] wrote {written}/{max_events} lines", flush=True)
            if written < max_events:
                time.sleep(interval)
    print(f"[generator] done — {written} lines written", flush=True)
    return 0


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Generate synthetic syslog lines for the controller demo.",
    )
    p.add_argument("--output", "-o", default="simulation_env/syslog_stream.log",
                   help="Path to the syslog file to write to.")
    p.add_argument("--interval", type=float, default=1.5,
                   help="Seconds between events.")
    p.add_argument("--max-events", type=int, default=20,
                   help="Stop after this many events.")
    p.add_argument("--append", action="store_true",
                   help="Append to the file instead of truncating.")
    return p


def main(argv: List[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    output = Path(args.output)
    if not output.is_absolute():
        output = _REPO_ROOT / output
    return run(output, args.interval, args.max_events, args.append)


if __name__ == "__main__":
    raise SystemExit(main())