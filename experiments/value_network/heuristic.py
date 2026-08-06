"""基于线性价值网络提供 (state, attacker_action, defender_action) → 价值的
启发式评估与先验。
"""

from __future__ import annotations

from typing import Optional

from experiments.env.intrusion_game import Action, IntrusionGame, State
from experiments.value_network.linear_value_net import LinearValueNetwork, load_default_network


def action_value(
    game: IntrusionGame,
    state: State,
    attacker_action: Action,
    defender_action: Action,
    network: Optional[LinearValueNetwork] = None,
) -> float:
    sim = game.clone()
    sim.set_state(state, steps_taken=game._steps_taken)  # noqa: SLF001
    result = sim.step(attacker_action, defender_action)
    net = network or load_default_network()
    return result.reward_attacker + 0.5 * net(result.state)


def policy_prior(
    state: State,
    attacker_action: Action,
    defender_action: Action,
    network: Optional[LinearValueNetwork] = None,
) -> float:
    """给 MCTS 一个简单先验：动作价值越高，先验越大。"""
    net = network or load_default_network()
    base = net(state)
    bonus = {
        "block": 0.1,
        "isolate": 0.15,
        "alert": 0.05,
    }.get(defender_action.name, 0.0)
    return math_sigmoid(base + bonus)


def math_sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math_exp(-x))


def math_exp(x: float) -> float:
    import math

    return math.exp(x)


__all__ = ["action_value", "policy_prior"]
