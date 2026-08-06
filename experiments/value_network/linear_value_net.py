"""基于启发式线性模型的轻量价值网络，仅依赖标准库。

权重通过离线训练的回归问题得到（最小化对
`experiments.env.state_encoder.encode_state` 与滚动 rollout 价值的
均方误差）。训练脚本位于 `experiments/value_network/train.py`。
本文件提供推理接口，可在 MCTS 中作为先验。
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from typing import List, Optional

from experiments.env.state_encoder import encode_state
from experiments.env.intrusion_game import State


DEFAULT_WEIGHTS = [
    0.45,   # phase
    -0.20,  # alerts
    0.05,   # defender_budget
    0.05,   # attacker_budget
    -0.30,  # detection_prob
    0.05,   # scan_events
    0.10,   # exploit_events
    0.10,   # dos_events
    0.20,   # exfil_events
    0.00,   # intrusion_active
]


@dataclass
class LinearValueNetwork:
    weights: List[float]

    def __post_init__(self) -> None:
        if not self.weights:
            self.weights = list(DEFAULT_WEIGHTS)

    def predict(self, state: State) -> float:
        x = encode_state(state)
        return sum(w * xi for w, xi in zip(self.weights, x))

    def __call__(self, state: State) -> float:
        return self.predict(state)


def load_default_network() -> LinearValueNetwork:
    """读取 `weights.txt`，若不存在则使用 `DEFAULT_WEIGHTS`。"""
    weights_path = os.path.join(os.path.dirname(__file__), "weights.txt")
    if os.path.exists(weights_path):
        with open(weights_path, "r", encoding="utf-8") as f:
            weights = [float(line.strip()) for line in f if line.strip()]
        return LinearValueNetwork(weights=weights)
    return LinearValueNetwork(weights=list(DEFAULT_WEIGHTS))


__all__ = ["LinearValueNetwork", "load_default_network", "DEFAULT_WEIGHTS"]
