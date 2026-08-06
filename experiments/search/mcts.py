"""蒙特卡洛树搜索（MCTS）。"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

from experiments.env.intrusion_game import Action, IntrusionGame, State
from experiments.value_network.torch_value_net import TorchValueNet


@dataclass
class MCTSNode:
    state: State
    steps_taken: int
    visits: int = 0
    value_sum: float = 0.0
    children: Dict[Tuple[str, str], "MCTSNode"] = field(default_factory=dict)
    untried: List[Tuple[Action, Action]] = field(default_factory=list)
    action_lookup: Dict[Tuple[str, str], Tuple[Action, Action]] = field(default_factory=dict)
    parent: Optional["MCTSNode"] = None

    @property
    def value(self) -> float:
        return self.value_sum / self.visits if self.visits else 0.0


def _terminal_value(state: State, depth: int) -> float:
    return (
        0.5 * state.phase
        + 0.05 * state.attacker_budget
        - 0.2 * state.alerts
        - 0.3 * state.detection_prob
    )


class MCTS:
    def __init__(
        self,
        exploration_constant: float = math.sqrt(2.0),
        rollout_depth: int = 4,
        discount: float = 0.95,
        policy_prior: Optional[Callable[[State, Action, Action], float]] = None,
        seed: Optional[int] = None,
        use_value_net: bool = False,
    ) -> None:
        self.c = exploration_constant
        self.rollout_depth = rollout_depth
        self.discount = discount
        self.policy_prior = policy_prior
        self.rng = random.Random(seed)
        self.use_value_net = use_value_net
        self._value_net: Optional[TorchValueNet] = None

    def _expand(self, game: IntrusionGame, node: MCTSNode) -> None:
        a_actions = game.legal_actions("attacker", node.state)
        d_actions = game.legal_actions("defender", node.state)
        node.untried = [(a, d) for a in a_actions for d in d_actions]
        node.action_lookup = {
            (a.name, d.name): (a, d) for (a, d) in node.untried
        }

    def _uct_select_key(self, node: MCTSNode, attacker_turn: bool) -> Tuple[str, str]:
        best_score = float("-inf")
        best_key: Optional[Tuple[str, str]] = None
        for key, child in node.children.items():
            exploitation = child.value if attacker_turn else -child.value
            exploration = self.c * math.sqrt(
                math.log(max(1, node.visits)) / max(1, child.visits)
            )
            score = exploitation + exploration
            if score > best_score:
                best_score = score
                best_key = key
        assert best_key is not None
        return best_key

    def _rollout(self, game: IntrusionGame) -> float:
        if self.use_value_net and self._value_net is not None:
            # Value-net rollout: value net at each state (not terminal yet),
            # no actual game rewards — approximate total future value.
            cumulative = 0.0
            discount = 1.0
            for _ in range(self.rollout_depth):
                if game.is_terminal():
                    break
                value = self._value_net.evaluate(game.state())
                cumulative += discount * value
                discount *= self.discount
                a_acts = game.legal_actions("attacker")
                d_acts = game.legal_actions("defender")
                game.step(self.rng.choice(a_acts), self.rng.choice(d_acts))
            return cumulative

        depth = 0
        cumulative = 0.0
        discount = 1.0
        while depth < self.rollout_depth and not game.is_terminal():
            a_acts = game.legal_actions("attacker")
            d_acts = game.legal_actions("defender")
            a = self.rng.choice(a_acts)
            d = self.rng.choice(d_acts)
            result = game.step(a, d)
            cumulative += discount * result.reward_attacker
            discount *= self.discount
            depth += 1
        cumulative += discount * _terminal_value(game.state(), 0)
        return cumulative

    def search(
        self,
        game: IntrusionGame,
        simulations: int,
        load_value_net: bool = False,
    ) -> Tuple[Action, Action, Dict[str, int]]:
        if load_value_net and not self.use_value_net:
            raise ValueError("use_value_net must be True to use load_value_net")

        if load_value_net and self._value_net is None:
            self._value_net = TorchValueNet.get_instance()

        root_state = game.state()
        root = MCTSNode(
            state=root_state,
            steps_taken=game._steps_taken,  # noqa: SLF001
        )
        self._expand(game, root)

        attacker_turn = True
        for _ in range(simulations):
            node = root
            sim_game = game.clone()

            # Selection
            while node.untried == [] and node.children:
                key = self._uct_select_key(node, attacker_turn)
                a, d = node.action_lookup[key]
                sim_game.step(a, d)
                node = node.children[key]
                attacker_turn = not attacker_turn

            # Expansion
            if node.untried:
                if self.policy_prior is not None:
                    node.untried.sort(
                        key=lambda pair: -self.policy_prior(node.state, *pair)
                    )
                pair = node.untried.pop(self.rng.randrange(len(node.untried)))
                sim_game.step(*pair)
                child = MCTSNode(
                    state=sim_game.state(),
                    steps_taken=sim_game._steps_taken,  # noqa: SLF001
                    parent=node,
                )
                key = (pair[0].name, pair[1].name)
                node.children[key] = child
                if not sim_game.is_terminal():
                    self._expand(sim_game, child)
                node = child

            # Simulation
            value = self._rollout(sim_game)

            # Backpropagation
            cur: Optional[MCTSNode] = node
            while cur is not None:
                cur.visits += 1
                cur.value_sum += value
                cur = cur.parent

        if not root.children:
            legal_a = game.legal_actions("attacker")
            legal_d = game.legal_actions("defender")
            return self.rng.choice(legal_a), self.rng.choice(legal_d), {"nodes": 1}

        best_key = max(root.children.items(), key=lambda kv: kv[1].visits)[0]
        a, d = root.action_lookup[best_key]
        return a, d, {"nodes": len(root.children)}


__all__ = ["MCTS", "MCTSNode"]
