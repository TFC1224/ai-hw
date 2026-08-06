"""Controller configuration: maps defender actions to router CLI commands.

For a real Cisco router, each command would be something like:
    ssh admin@{router} "access-list 100 deny ip host {src_ip} any"

We intentionally keep the templates *abstract* — fill in the SSH user,
router hostname, ACL numbers, etc. in this file. Production deployments
should keep this file out of source control (or at least out of public
forks) because the templates encode network topology.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional


# ---------------------------------------------------------------------------
# Defaults
# ---------------------------------------------------------------------------

DEFAULT_DECISION_URL = os.environ.get(
    "DECISION_ENGINE_URL", "http://localhost:8000/decide",
)
DEFAULT_HEALTH_URL = os.environ.get(
    "DECISION_ENGINE_HEALTH_URL", "http://localhost:8000/health",
)

DEFAULT_SYSLOG_PATH = os.environ.get(
    "SYSLOG_PATH", "simulation_env/syslog_stream.log",
)
DEFAULT_POLL_INTERVAL = float(os.environ.get("SYSLOG_POLL_INTERVAL", "2.0"))
DEFAULT_BATCH_SIZE = int(os.environ.get("SYSLOG_BATCH_SIZE", "16"))

DEFAULT_TRANSLATOR_BACKEND = os.environ.get("TRANSLATOR_BACKEND", "regex")
DEFAULT_DISPATCH_BACKEND = os.environ.get("DISPATCH_BACKEND", "dry_run")

# Router SSH credentials / endpoint (only used by CLISubprocessBackend).
DEFAULT_ROUTER_HOST = os.environ.get("ROUTER_HOST", "192.168.56.10")
DEFAULT_ROUTER_USER = os.environ.get("ROUTER_USER", "admin")
DEFAULT_SSH_KEY = os.environ.get("ROUTER_SSH_KEY", "~/.ssh/id_rsa")


# ---------------------------------------------------------------------------
# Action -> CLI template routing
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ActionTemplate:
    """Renderable template for a defender action.

    The placeholders are filled in by `ActionDispatcher` using the
    `DispatchContext` provided to it. Supported placeholders:
        {router}    — router hostname (or ip)
        {user}      — ssh username
        {acl}       — ACL number
        {src_ip}    — source IP extracted from the syslog (best-effort)
        {dst_ip}    — destination IP extracted from the syslog (best-effort)
        {state}     — JSON dump of the current 5-D state
    """

    action: str
    template: str
    description: str = ""


# Each entry maps a defender_action -> an ACL-style CLI command.
DEFAULT_TEMPLATES: Dict[str, ActionTemplate] = {
    "observe": ActionTemplate(
        action="observe",
        template="ssh {user}@{router} 'show logging | tail'",
        description="Read latest log lines; do not modify router state.",
    ),
    "alert": ActionTemplate(
        action="alert",
        template="ssh {user}@{router} 'logging trap informational'",
        description="Raise log level to catch more detail on the next event.",
    ),
    "block": ActionTemplate(
        action="block",
        template=(
            "ssh -i {ssh_key} {user}@{router} "
            "'conf t ; access-list {acl} deny ip host {src_ip} any ; end ; write mem'"
        ),
        description="Insert a deny ACL entry for the offending source IP.",
    ),
    "isolate": ActionTemplate(
        action="isolate",
        template=(
            "ssh -i {ssh_key} {user}@{router} "
            "'conf t ; interface {iface} ; shutdown ; end'"
        ),
        description="Take the offending interface administratively down.",
    ),
    "raise_threshold": ActionTemplate(
        action="raise_threshold",
        template=(
            "ssh -i {ssh_key} {user}@{router} "
            "'conf t ; access-list {acl} deny tcp any any eq 22 ; end'"
        ),
        description="Insert a deny rule for the highest-risk port class.",
    ),
    "reassign_resources": ActionTemplate(
        action="reassign_resources",
        template=(
            "ssh -i {ssh_key} {user}@{router} "
            "'conf t ; monitor session 1 source vlan 10 ; end'"
        ),
        description="Spin up a SPAN session to capture more traffic.",
    ),
}


# ---------------------------------------------------------------------------
# Dispatch context — the variables the templates can reference
# ---------------------------------------------------------------------------

@dataclass
class DispatchContext:
    """All variables available to action templates."""

    router: str = DEFAULT_ROUTER_HOST
    user: str = DEFAULT_ROUTER_USER
    ssh_key: str = DEFAULT_SSH_KEY
    acl: int = 100
    iface: str = "GigabitEthernet0/1"
    src_ip: str = "0.0.0.0"
    dst_ip: str = "0.0.0.0"
    state_json: str = "{}"

    def as_dict(self) -> Dict[str, str]:
        return {
            "router": self.router,
            "user": self.user,
            "ssh_key": self.ssh_key,
            "acl": str(self.acl),
            "iface": self.iface,
            "src_ip": self.src_ip,
            "dst_ip": self.dst_ip,
            "state": self.state_json,
        }


# ---------------------------------------------------------------------------
# IP extraction helpers (best-effort, used by the controller)
# ---------------------------------------------------------------------------

import re  # noqa: E402  (placed here so module top stays clean)

_IPV4_RE = re.compile(
    r"\b(?:\d{1,3}\.){3}\d{1,3}\b",
)


def extract_first_ip(text: str, fallback: str = "0.0.0.0") -> str:
    """Return the first IPv4-looking token in ``text``, or ``fallback``."""

    m = _IPV4_RE.search(text or "")
    return m.group(0) if m else fallback


def extract_two_ips(text: str, fallback: str = "0.0.0.0") -> tuple[str, str]:
    """Return up to two distinct IPv4s as ``(src, dst)``."""

    matches = _IPV4_RE.findall(text or "")
    if not matches:
        return (fallback, fallback)
    if len(matches) == 1:
        return (matches[0], fallback)
    return (matches[0], matches[1])


__all__ = [
    "DEFAULT_DECISION_URL",
    "DEFAULT_HEALTH_URL",
    "DEFAULT_SYSLOG_PATH",
    "DEFAULT_POLL_INTERVAL",
    "DEFAULT_BATCH_SIZE",
    "DEFAULT_TRANSLATOR_BACKEND",
    "DEFAULT_DISPATCH_BACKEND",
    "DEFAULT_ROUTER_HOST",
    "DEFAULT_ROUTER_USER",
    "DEFAULT_SSH_KEY",
    "ActionTemplate",
    "DEFAULT_TEMPLATES",
    "DispatchContext",
    "extract_first_ip",
    "extract_two_ips",
]