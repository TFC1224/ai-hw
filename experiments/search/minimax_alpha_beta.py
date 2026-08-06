"""极小极大搜索与 α-β 剪枝实现。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple

from experiments.env.intrusion_game import Action, IntrusionGame, State


@dataclass
class SearchStats:
    nodes_visited: int = 0
    nodes_pruned: int = 0
    depth_reached: int = 0


def _attacker_reward(game: IntrusionGame) -> float:
    return 0.0


def _terminal_value(state: State, depth: int) -> float:
    """启发式评估：阶段越靠后、攻击者预算越高、告警越少，对攻击者越有利。"""
    attacker_advantage = (
        0.5 * state.phase
        + 0.05 * state.attacker_budget
        - 0.2 * state.alerts
        - 0.3 * state.detection_prob
    )
    return attacker_advantage


def _order_actions(actions: List[Action], state: State, actor: str) -> List[Action]:
    """简单动作排序：基于名字的稳定顺序，保证剪枝效果可解释。"""
    priority = {
        "block": 0,
        "isolate": 1,
        "alert": 2,
        "raise_threshold": 3,
        "reassign_resources": 4,
        "observe": 5,
        "exfil": 0,
        "exploit": 1,
        "dos": 2,
        "scan": 3,
    }
    return sorted(actions, key=lambda a: priority.get(a.name, 99))


def minimax(
    game: IntrusionGame,
    depth: int,
    maximizing: bool,
    stats: Optional[SearchStats] = None,
) -> Tuple[float, Optional[Tuple[Action, Action]]]:
    if stats is None:
        stats = SearchStats()
    state = game.state()
    stats.nodes_visited += 1
    if depth == 0 or game.is_terminal():
        stats.depth_reached = max(stats.depth_reached, depth)
        return _terminal_value(state, depth), None

    legal_a = game.legal_actions("attacker", state)
    legal_d = game.legal_actions("defender", state)
    legal_a = _order_actions(legal_a, state, "attacker")
    legal_d = _order_actions(legal_d, state, "defender")

    if maximizing:
        best_value = float("-inf")
        best_pair: Optional[Tuple[Action, Action]] = None
        for a in legal_a:
            for d in legal_d:
                child = game.clone()
                child.set_state(state, steps_taken=game._steps_taken)  # noqa: SLF001
                result = child.step(a, d)
                value, _ = minimax(child, depth - 1, False, stats)
                if value > best_value:
                    best_value = value
                    best_pair = (a, d)
        return best_value, best_pair
    else:
        best_value = float("inf")
        best_pair = None
        for a in legal_a:
            for d in legal_d:
                child = game.clone()
                child.set_state(state, steps_taken=game._steps_taken)  # noqa: SLF001
                result = child.step(a, d)
                value, _ = minimax(child, depth - 1, True, stats)
                if value < best_value:
                    best_value = value
                    best_pair = (a, d)
        return best_value, best_pair


def alpha_beta(
    game: IntrusionGame,
    depth: int,
    maximizing: bool,
    alpha: float = float("-inf"),
    beta: float = float("inf"),
    order_actions: bool = True,
    stats: Optional[SearchStats] = None,
) -> Tuple[float, Optional[Tuple[Action, Action]]]:
    if stats is None:
        stats = SearchStats()
    state = game.state()
    stats.nodes_visited += 1
    if depth == 0 or game.is_terminal():
        stats.depth_reached = max(stats.depth_reached, depth)
        return _terminal_value(state, depth), None

    legal_a = game.legal_actions("attacker", state)
    legal_d = game.legal_actions("defender", state)
    if order_actions:
        legal_a = _order_actions(legal_a, state, "attacker")
        legal_d = _order_actions(legal_d, state, "defender")

    best_pair: Optional[Tuple[Action, Action]] = None
    if maximizing:
        value = float("-inf")
        for a in legal_a:
            for d in legal_d:
                child = game.clone()
                child.set_state(state, steps_taken=game._steps_taken)  # noqa: SLF001
                child.step(a, d)
                child_value, _ = alpha_beta(child, depth - 1, False, alpha, beta, order_actions, stats)
                if child_value > value:
                    value = child_value
                    best_pair = (a, d)
                if value > alpha:
                    alpha = value
                if alpha >= beta:
                    stats.nodes_pruned += 1
                    return value, best_pair
        return value, best_pair
    else:
        value = float("inf")
        for a in legal_a:
            for d in legal_d:
                child = game.clone()
                child.set_state(state, steps_taken=game._steps_taken)  # noqa: SLF001
                child.step(a, d)
                child_value, _ = alpha_beta(child, depth - 1, True, alpha, beta, order_actions, stats)
                if child_value < value:
                    value = child_value
                    best_pair = (a, d)
                if value < beta:
                    beta = value
                if alpha >= beta:
                    stats.nodes_pruned += 1
                    return value, best_pair
        return value, best_pair


__all__ = ["minimax", "alpha_beta", "SearchStats"]
