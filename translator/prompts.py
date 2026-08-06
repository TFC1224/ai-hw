"""Prompts for the state-translator LLM.

Mirrors the conventions of `experiments/llm_prior/client.py` (same base
gateway, same model defaults) but emits the **5-dimensional state schema**
required by the decision engine instead of the defender-action prior.
"""

from __future__ import annotations

import os
import textwrap

# ---------------------------------------------------------------------------
# Network configuration — match `experiments/llm_prior/client.py`
# ---------------------------------------------------------------------------

DEFAULT_BASE_URL = "http://aigw.dlut.edu.cn/v1"
DEFAULT_API_KEY_ENV = "LLM_API_KEY"

# Fallback key (taken from `实验平台以及api.md` for the DLUT aigw gateway) used
# ONLY when the env var is unset. Production deployments should always set
# LLM_API_KEY instead of relying on this default.
_DEFAULT_API_KEY_FALLBACK = (
    "sk-Ae2KPZ9dzsB6b0t4pxo8MGIkuCJ1eoijPJg5i6wqMZVgOu3v"
)


def get_api_key() -> str:
    """Return the LLM API key, preferring the env var."""
    return os.environ.get(DEFAULT_API_KEY_ENV, _DEFAULT_API_KEY_FALLBACK)


DEFAULT_MODEL = os.environ.get("TRANSLATOR_MODEL", "Qwen3.5-35B-A3B")
DEFAULT_TIMEOUT = 30.0

# Max tokens kept tight: the response is a tiny JSON object, ~80 tokens.
DEFAULT_MAX_TOKENS = 192


# ---------------------------------------------------------------------------
# System prompt — instructs the model to output strictly the 5-D state.
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = textwrap.dedent(
    """\
    你是一个网络安全态势感知模型。给定一段 IDS/防火墙/SIEM 告警或 syslog
    原文，输出一个 **严格** 的 JSON 对象（不要 markdown 代码块、不要任何
    思考过程、不要额外解释），字段含义如下：

    {
      "phase":             int (0..3)  // 攻击阶段：0=侦察 1=渗透 2=提权 3=渗出
      "alerts":            int (>=0)   // 当前累计告警条数（合理估计，<=1000）
      "defender_budget":   float (0..20) // 防守方剩余预算（按成本估算）
      "attacker_budget":   float (0..20) // 攻击方剩余预算（按动作消耗估算）
      "detection_prob":    float (0..1) // 估计的 IDS 当前检测概率
      "rationale":         string      // 一句话中文解释（不超过 30 字）
    }

    判定规则：
    - PortScan/SSH-Patator/FTP-Patator/Probe → phase=0, detection_prob 高
    - Exploit/Web-Attack/SQL-Injection      → phase=1, alerts 上升
    - Infiltration/Privilege escalation     → phase=2
    - Bot/Botnet/Exfiltration               → phase=3, defender_budget 消耗大
    - DoS/DDoS                              → phase=1 或 2, alerts 急剧上升
    - 默认（无明显攻击）                    → phase=0, alerts=0, detection_prob≈0.23

    只输出 JSON。
    """
).strip()


# ---------------------------------------------------------------------------
# Few-shot examples — included in the user message (not the system prompt)
# to keep the system prompt stable across deployments.
# ---------------------------------------------------------------------------

FEWSHOT_USER_1 = (
    "May 12 10:14:22 router1 %SEC-6-IPACCESSLOGP: list 100 denied tcp "
    "10.0.0.5(42321) -> 192.168.1.10(22), 1 packet"
)

FEWSHOT_ASSISTANT_1 = (
    '{"phase":0,"alerts":1,"defender_budget":9.5,"attacker_budget":9.9,'
    '"detection_prob":0.55,"rationale":"端口扫描被 ACL 拦截"}'
)

FEWSHOT_USER_2 = (
    "Snort: [1:2014123:4] ET EXPLOIT SQL Injection attempt "
    "src=203.0.113.45 dst=192.168.1.20 [Classification: Web Application Attack]"
)

FEWSHOT_ASSISTANT_2 = (
    '{"phase":1,"alerts":3,"defender_budget":8.0,"attacker_budget":8.5,'
    '"detection_prob":0.65,"rationale":"SQL 注入渗透尝试"}'
)

FEWSHOT_USER_3 = (
    "Suricata: [1:2024890:6] ET POLICY Outgoing Basic Auth Base64 HTTP Password"
    " src=192.168.1.50 dst=198.51.100.7 [Classification: Attempted Information Leak]"
)

FEWSHOT_ASSISTANT_3 = (
    '{"phase":3,"alerts":7,"defender_budget":5.0,"attacker_budget":4.0,'
    '"detection_prob":0.80,"rationale":"凭据外泄，需立即隔离"}'
)


def build_user_message(syslog_text: str) -> str:
    """Return the few-shot-augmented user message for a single syslog input."""

    parts = [
        f"以下是若干参考示例，请按相同风格输出 JSON：\n",
        f"[示例1] syslog: {FEWSHOT_USER_1}",
        f"           JSON: {FEWSHOT_ASSISTANT_1}\n",
        f"[示例2] syslog: {FEWSHOT_USER_2}",
        f"           JSON: {FEWSHOT_ASSISTANT_2}\n",
        f"[示例3] syslog: {FEWSHOT_USER_3}",
        f"           JSON: {FEWSHOT_ASSISTANT_3}\n",
        f"[待解析] syslog: {syslog_text.strip()}",
        f"           JSON:",
    ]
    return "\n".join(parts)


__all__ = [
    "DEFAULT_BASE_URL",
    "DEFAULT_API_KEY_ENV",
    "get_api_key",
    "DEFAULT_MODEL",
    "DEFAULT_TIMEOUT",
    "DEFAULT_MAX_TOKENS",
    "SYSTEM_PROMPT",
    "build_user_message",
]