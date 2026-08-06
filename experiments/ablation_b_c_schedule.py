"""消融 B：UCB 探索常数 C 调度策略消融。

目的：检验 §7.2.3 "假设 A（prior 偏差放大）"——
如果动态衰减 C（如 C=√2/sqrt(sims)）能恢复 MCTS+ValueNet 性能，
则偏差放大是主因（恒定 C 让 prior 偏差被反复强化）。

实现方式：在 MCTS 节点上 patch exploration_constant。
- 静态 C：所有节点使用相同常数
- 动态 C：根据已访问次数调整（每次 _uct_select_key 时按 child.visits 衰减）

输出：experiments/runs/ablation_b_c_schedule/results.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Windows GBK 控制台兼容
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

import math
import time

from experiments.env.intrusion_game import IntrusionGame
from experiments.search.mcts import MCTS, MCTSNode


def _play_one_game(method: str, c_value, sims: int, seed: int, initial_p: float = 0.40) -> dict:
    """跑一局，返回结果字典。"""
    game = IntrusionGame(seed=seed, detection_prob=initial_p)
    game.reset()
    use_vn = (method == "mcts_vn")
    mcts = MCTS(exploration_constant=math.sqrt(2.0), seed=seed,
                use_value_net=use_vn, rollout_depth=4)

    # 动态 C：patch _uct_select_key，让 c 随访问次数衰减
    if isinstance(c_value, str) and c_value.startswith("decay"):
        mode = c_value
        C_BASE = math.sqrt(2.0)
        def _dynamic_uct_select_key(node: MCTSNode, attacker_turn: bool):
            best_score = float("-inf")
            best_key = None
            for key, child in node.children.items():
                exploitation = child.value if attacker_turn else -child.value
                if mode == "decay_sqrt":
                    c_now = C_BASE / math.sqrt(max(1, child.visits))
                elif mode == "decay_log":
                    c_now = C_BASE / math.log(max(2, child.visits + 1))
                else:
                    c_now = C_BASE
                exploration = c_now * math.sqrt(
                    math.log(max(1, node.visits)) / max(1, child.visits)
                )
                score = exploitation + exploration
                if score > best_score:
                    best_score = score
                    best_key = key
            assert best_key is not None
            return best_key
        mcts._uct_select_key = _dynamic_uct_select_key

    steps = 0
    while not game.is_terminal() and steps < 50:
        if use_vn:
            action, _, _ = mcts.search(game, simulations=sims, load_value_net=True)
        else:
            action, _, _ = mcts.search(game, simulations=sims)
        game.step(*action)
        steps += 1

    final = game.state()
    attacker_won = (final.phase >= 3)
    return {"method": method, "seed": seed, "sims": sims,
            "winner": "attacker" if attacker_won else "defender",
            "steps": steps, "phase_final": final.phase}


def _dynamic_c(mode: str, sims: int) -> float:
    """兼容旧接口的全局 C 估计（仅用于日志）。"""
    if mode == "decay_sqrt":
        return math.sqrt(2.0) / math.sqrt(max(1, sims))
    elif mode == "decay_log":
        return math.sqrt(2.0) / math.log(max(2, sims + 1))
    else:
        return math.sqrt(2.0)


def _run_config(method: str, c_label: str, c_value, sims: int, n: int,
                seeds: list[int], initial_p: float) -> dict:
    """跑一个 (method, c, sims) 配置的 n 局实验。"""
    results = [_play_one_game(method, c_value, sims, s, initial_p) for s in seeds[:n]]
    dwr = sum(1 for r in results if r["winner"] == "defender") / len(results)
    return {
        "method": method, "c_label": c_label, "sims": sims, "n": len(results),
        "dwr": dwr, "dwr_ci": 1.96 * math.sqrt(dwr * (1 - dwr) / len(results))
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=50, help="每配置局数")
    parser.add_argument("--seeds", type=str,
                        default="42,123,456,789,2024,7777,8888,9999,10000,12345")
    parser.add_argument("--sims-list", type=str, default="200,800,1600")
    parser.add_argument("--initial-p", type=float, default=0.40)
    parser.add_argument("--out", type=str, default="experiments/runs/ablation_b_c_schedule")
    args = parser.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    seeds = [int(s) for s in args.seeds.split(",")]
    sims_list = [int(s) for s in args.sims_list.split(",")]

    c_configs = [
        ("C_sqrt2", math.sqrt(2.0)),
        ("C_1.0",   1.0),
        ("C_0.5",   0.5),
        ("C_decay_sqrt", "decay_sqrt"),
        ("C_decay_log",  "decay_log"),
    ]

    methods = ["mcts", "mcts_vn"]
    all_results = []

    print(f"[B] C 调度消融：{len(c_configs)} 种 C × {len(methods)} 方法 × {len(sims_list)} sims × {args.n} 局")
    t0 = time.time()
    for sims in sims_list:
        for c_label, c_val in c_configs:
            for method in methods:
                r = _run_config(method, c_label, c_val, sims, args.n, seeds, args.initial_p)
                all_results.append(r)
                print(f"  sims={sims:4d} | {c_label:14s} | {method:8s} | DWR={r['dwr']*100:5.1f}% ± {r['dwr_ci']*100:4.1f}%")
    elapsed = time.time() - t0
    print(f"\n[B] 总耗时 {elapsed:.1f}s（{elapsed/60:.1f}min）")

    with open(out / "results.json", "w") as f:
        json.dump({"results": all_results, "elapsed_sec": elapsed}, f, indent=2)

    # 诊断
    print(f"\n[B] 诊断：")
    for sims in sims_list:
        baseline = next((r for r in all_results if r["sims"] == sims and r["method"] == "mcts" and r["c_label"] == "C_sqrt2"), None)
        for r in all_results:
            if r["sims"] == sims and r["method"] == "mcts_vn":
                delta = r["dwr"] - baseline["dwr"]
                marker = "[+]" if delta > 0.05 else ("[-]" if delta < -0.05 else "[=]")
                print(f"  sims={sims} | mcts_vn[{r['c_label']}] delta={delta*100:+5.1f}pp {marker}")
    print(f"\n[B] 完成。输出：{out}/results.json")


if __name__ == "__main__":
    main()
