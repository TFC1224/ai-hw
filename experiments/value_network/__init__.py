"""价值网络模块。

子模块：
- linear_value_net.py : 纯 Python 启发式线性价值网络（无依赖）
- heuristic.py        : 基于线性网络的先验函数
- train.py            : PyTorch GPU 训练脚本
- torch_value_net.py  : PyTorch GPU 推理接口

快速开始：
    # 训练（需要 GPU）
    python -m experiments.value_network.train

    # 推理
    from experiments.value_network.torch_value_net import TorchValueNet
    net = TorchValueNet.get_instance()
    value = net.evaluate(game.state())
"""

from experiments.value_network.linear_value_net import (
    DEFAULT_WEIGHTS,
    LinearValueNetwork,
    load_default_network,
)
from experiments.value_network.heuristic import action_value, policy_prior

__all__ = [
    "DEFAULT_WEIGHTS",
    "LinearValueNetwork",
    "load_default_network",
    "action_value",
    "policy_prior",
]
