"""把 State 编码为特征向量，方便搜索和神经网络使用。"""

from __future__ import annotations

from typing import List

from experiments.env.intrusion_game import State


FEATURE_NAMES: List[str] = [
    "phase",
    "alerts",
    "defender_budget",
    "attacker_budget",
    "detection_prob",
    "scan_events",
    "exploit_events",
    "dos_events",
    "exfil_events",
    "intrusion_active",
]


def encode_state(state: State) -> List[float]:
    return [
        float(state.phase),
        float(state.alerts),
        float(state.defender_budget),
        float(state.attacker_budget),
        float(state.detection_prob),
        float(state.traffic.get("scan_events", 0.0)),
        float(state.traffic.get("exploit_events", 0.0)),
        float(state.traffic.get("dos_events", 0.0)),
        float(state.traffic.get("exfil_events", 0.0)),
        1.0 if state.intrusion_active else 0.0,
    ]


__all__ = ["encode_state", "FEATURE_NAMES"]
