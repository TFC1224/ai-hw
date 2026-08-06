"""GPU 加速的价值网络推理接口。

从 experiments/value_network/value_net.pt 加载训练好的模型，
提供 evaluate(state: State) -> float 方法，比 CPU 版本快 ~100 倍。

使用方式：
    from experiments.value_network.torch_value_net import TorchValueNet

    net = TorchValueNet.get_instance()
    value = net.evaluate(game.state())
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import ClassVar, Optional

import torch
import torch.nn as nn

from experiments.env.intrusion_game import State
from experiments.env.state_encoder import encode_state

# ---------------------------------------------------------------------------
# 路径
# ---------------------------------------------------------------------------

_OUT_DIR   = Path(__file__).parent
_MODEL_PATH = _OUT_DIR / "value_net.pt"


# ---------------------------------------------------------------------------
# 网络结构（与 train.py 保持一致）
# ---------------------------------------------------------------------------

class _ValueNet(nn.Module):
    def __init__(self, input_dim: int = 10, hidden_dim: int = 128) -> None:
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.LayerNorm(hidden_dim),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(hidden_dim, hidden_dim),
            nn.LayerNorm(hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, 1),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x).squeeze(-1)


# ---------------------------------------------------------------------------
# 单例推理接口
# ---------------------------------------------------------------------------

class TorchValueNet:
    """GPU 价值网络推理单例。"""

    _instance: ClassVar[Optional["TorchValueNet"]] = None
    _model:    ClassVar[Optional[_ValueNet]]       = None
    _mean:     ClassVar[Optional[torch.Tensor]]    = None
    _std:      ClassVar[Optional[torch.Tensor]]    = None
    _device:   ClassVar[Optional[torch.device]]    = None

    @classmethod
    def get_instance(cls, model_path: Optional[Path] = None) -> "TorchValueNet":
        """懒加载单例（线程不安全，仅在单线程实验中使用）。"""
        if cls._instance is not None:
            return cls._instance

        path = model_path or _MODEL_PATH
        if not path.exists():
            raise FileNotFoundError(
                f"价值网络权重不存在: {path}\n"
                f"请先运行: python -m experiments.value_network.train"
            )

        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        ckpt   = torch.load(path, map_location=device, weights_only=True)

        mean_val = ckpt["mean"]
        std_val  = ckpt["std"]
        feat_dim = ckpt.get("feature_dim", 10)

        model = _ValueNet(input_dim=feat_dim).to(device)
        model.load_state_dict(ckpt["model_state_dict"])
        model.eval()

        cls._model   = model
        cls._mean    = mean_val.to(device)
        cls._std     = std_val.to(device)
        cls._device  = device
        cls._instance = cls()
        print(f"[TorchValueNet] 已加载: {path} | 设备: {device}")
        return cls._instance

    @classmethod
    def is_available(cls) -> bool:
        """检查模型权重文件是否存在。"""
        return _MODEL_PATH.exists()

    def evaluate(self, state: State) -> float:
        """给定博弈状态，返回攻击者视角的价值评估（标量）。

        正值越大 → 对攻击者越有利（对防守者越不利）。
        """
        x = torch.FloatTensor(encode_state(state)).to(self._device)
        x = (x - self._mean[0]) / self._std[0]
        with torch.no_grad():
            value = float(self._model(x.unsqueeze(0)).item())
        return value

    def evaluate_batch(self, states: list[State]) -> list[float]:
        """批量评估（GPU 加速）。"""
        if not states:
            return []
        X = torch.stack([
            torch.FloatTensor(encode_state(s)) for s in states
        ]).to(self._device)
        X = (X - self._mean[0]) / self._std[0]
        with torch.no_grad():
            values = self._model(X).cpu().tolist()
        return values

    def reset_instance(cls) -> None:
        """重新加载（模型权重更新后调用）。"""
        cls._instance = None
        cls._model    = None
        cls._mean     = None
        cls._std      = None


__all__ = ["TorchValueNet"]
