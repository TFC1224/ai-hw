"""统一攻防博弈环境接口。

仅使用 Python 标准库，便于无依赖快速跑通。真实数据校准步骤在
`experiments.data_calibration` 中实现，环境只暴露博弈搜索需要的
接口：`reset`, `legal_actions`, `step`, `is_terminal`, `render`,
`clone`。
"""

from __future__ import annotations

import copy
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


@dataclass
class Action:
    name: str
    actor: str  # "attacker" or "defender"
    cost: float = 0.0


@dataclass
class StepResult:
    state: "State"
    reward_attacker: float
    reward_defender: float
    terminated: bool
    info: Dict[str, float] = field(default_factory=dict)


@dataclass
class State:
    """最小可运行的状态：阶段、流量统计、告警、剩余预算。"""

    phase: int = 0  # 0..num_phases-1
    traffic: Dict[str, float] = field(default_factory=dict)
    alerts: int = 0
    defender_budget: float = 10.0
    attacker_budget: float = 10.0
    detection_prob: float = 0.7  # 由数据校准
    intrusion_active: bool = True


class IntrusionGame:
    """攻击者—防守者二人零和序贯博弈的轻量环境。"""

    def __init__(
        self,
        num_phases: int = 4,
        max_steps: int = 10,
        attack_categories: Optional[List[str]] = None,
        defender_actions: Optional[List[str]] = None,
        detection_prob: float = 0.7,
        seed: Optional[int] = None,
    ) -> None:
        self.num_phases = num_phases
        self.max_steps = max_steps
        self.detection_prob = detection_prob
        self.attack_categories = attack_categories or [
            "scan",
            "exploit",
            "dos",
            "exfil",
        ]
        self.defender_actions = defender_actions or [
            "observe",
            "alert",
            "block",
            "isolate",
            "raise_threshold",
            "reassign_resources",
        ]
        self.rng = random.Random(seed)
        self._state: Optional[State] = None
        self._steps_taken = 0

    # ---------- 标准接口 ----------

    def reset(self) -> State:
        self._state = State(detection_prob=self.detection_prob)
        self._steps_taken = 0
        return copy.deepcopy(self._state)

    def legal_actions(self, actor: str, state: Optional[State] = None) -> List[Action]:
        s = state or self._state
        assert s is not None
        if actor == "attacker":
            return [Action(name=a, actor="attacker", cost=1.0) for a in self.attack_categories]
        actions = [Action(name="observe", actor="defender", cost=0.0)]
        for name in self.defender_actions:
            if name == "observe":
                continue
            cost = {
                "alert": 0.5,
                "block": 1.0,
                "isolate": 2.0,
                "raise_threshold": 0.5,
                "reassign_resources": 1.5,
            }.get(name, 1.0)
            if s.defender_budget >= cost:
                actions.append(Action(name=name, actor="defender", cost=cost))
        return actions

    def step(self, attacker_action: Action, defender_action: Action) -> StepResult:
        assert self._state is not None
        s = self._state
        s.attacker_budget = max(0.0, s.attacker_budget - attacker_action.cost)
        s.defender_budget = max(0.0, s.defender_budget - defender_action.cost)

        detected = self.rng.random() < s.detection_prob
        reward_attacker = 0.0
        reward_defender = 0.0

        if attacker_action.name == "scan":
            reward_attacker += 0.2
            s.traffic["scan_events"] = s.traffic.get("scan_events", 0.0) + 1.0
            if defender_action.name == "block":
                reward_attacker -= 0.2
                s.detection_prob = min(0.95, s.detection_prob + 0.05)
        elif attacker_action.name == "exploit":
            reward_attacker += 0.4 if not detected else 0.0
            if defender_action.name in ("block", "isolate") and detected:
                reward_attacker -= 2.5
                s.defender_budget = max(0.0, s.defender_budget - 0.5)
        elif attacker_action.name == "dos":
            reward_attacker += 0.3 if not detected else 0.0
            if defender_action.name == "raise_threshold" and detected:
                reward_attacker -= 1.2
        elif attacker_action.name == "exfil":
            reward_attacker += 0.5 if not detected else 0.0
            if defender_action.name == "isolate" and detected:
                reward_attacker -= 2.5

        if detected:
            reward_attacker -= 0.3
            reward_defender += 0.3
            s.alerts += 1
        if defender_action.name == "alert":
            s.detection_prob = min(0.95, s.detection_prob + 0.05)
        if defender_action.name == "reassign_resources":
            s.detection_prob = min(0.95, s.detection_prob + 0.02)

        if attacker_action.name in ("exploit", "dos", "exfil"):
            s.phase = min(self.num_phases - 1, s.phase + 1)

        reward_defender = -reward_attacker
        self._steps_taken += 1
        terminated = self.is_terminal()
        info = {
            "detected": float(detected),
            "phase": float(s.phase),
            "defender_budget": s.defender_budget,
            "attacker_budget": s.attacker_budget,
        }
        return StepResult(
            state=copy.deepcopy(s),
            reward_attacker=reward_attacker,
            reward_defender=reward_defender,
            terminated=terminated,
            info=info,
        )

    def is_terminal(self) -> bool:
        s = self._state
        if s is None:
            return True
        if self._steps_taken >= self.max_steps:
            return True
        if s.defender_budget <= 0.0 and s.attacker_budget <= 0.0:
            return True
        if s.phase >= self.num_phases - 1 and s.attacker_budget <= 0.0:
            return True
        return False

    def render(self) -> str:
        s = self._state
        if s is None:
            return "<empty>"
        return (
            f"phase={s.phase} alerts={s.alerts} "
            f"def_budget={s.defender_budget:.1f} atk_budget={s.attacker_budget:.1f} "
            f"det_prob={s.detection_prob:.2f}"
        )

    def clone(self) -> "IntrusionGame":
        new = IntrusionGame(
            num_phases=self.num_phases,
            max_steps=self.max_steps,
            attack_categories=list(self.attack_categories),
            defender_actions=list(self.defender_actions),
            detection_prob=self.detection_prob,
        )
        if self._state is not None:
            new._state = copy.deepcopy(self._state)
            new._steps_taken = self._steps_taken
        return new

    def state(self) -> State:
        assert self._state is not None
        return copy.deepcopy(self._state)

    def set_state(self, state: State, steps_taken: int = 0) -> None:
        self._state = copy.deepcopy(state)
        self._steps_taken = steps_taken


__all__ = ["IntrusionGame", "State", "Action", "StepResult"]
