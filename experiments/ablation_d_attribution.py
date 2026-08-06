"""消融 D：Prior 偏差 vs 价值网络过拟合——综合归因实验。

目的：直接对比「不同强度的 prior 注入」，
将 §7.2.3 高 sims 退化的原因分解到 prior 强度维度。

设计：
- 维度（prior 强度）：no_prior / weak_prior (0.1×) / strong_prior (1.0×)
- 通过修改 value_net 的输出乘以 prior_scale 实现 prior 强度控制

注意：本实验需消融 A 已训练好的 value_net（experiments/runs/ablation_a_training/value_net.pt）。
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
from experiments.search.mcts import MCTS


def _play_with_prior_strength(sims: int, prior_scale: float, seed: int,
                              initial_p: float = 0.40) -> dict:
    """prior_scale ∈ {0.0, 0.1, 1.0} —— 模拟 prior 强度消融。

    实现：通过临时包装 value_net.evaluate 实现：value = orig_value * prior_scale。
    """
    game = IntrusionGame(seed=seed, detection_prob=initial_p)
    game.reset()
    mcts = MCTS(exploration_constant=math.sqrt(2.0), seed=seed,
                use_value_net=True, rollout_depth=4)

    # 如果 prior_scale < 1.0，wrap value_net 评估函数
    if prior_scale < 1.0 and mcts._value_net is not None:
        original_eval = mcts._value_net.evaluate
        scale = prior_scale
        def scaled_eval(s, _orig=original_eval, _s=scale):
            return _orig(s) * _s
        mcts._value_net.evaluate = scaled_eval

    steps = 0
    while not game.is_terminal() and steps < 50:
        action, _, _ = mcts.search(game, simulations=sims, load_value_net=True)
        game.step(*action)
        steps += 1

    final = game.state()
    attacker_won = (final.phase >= 3)
    return {"seed": seed, "sims": sims, "prior_scale": prior_scale,
            "winner": "attacker" if attacker_won else "defender",
            "steps": steps, "phase_final": final.phase}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=30)
    parser.add_argument("--seeds", type=str, default="42,123,456,789,2024")
    parser.add_argument("--sims", type=int, default=1600, help="重点观察 sims=1600（退化区）")
    parser.add_argument("--initial-p", type=float, default=0.40)
    parser.add_argument("--out", type=str, default="experiments/runs/ablation_d_attribution")
    args = parser.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    seeds = [int(s) for s in args.seeds.split(",")]
    prior_scales = [0.0, 0.1, 1.0]  # no_prior / weak / strong

    grid_results = []
    print(f"[D] Prior 偏差归因：{len(prior_scales)} prior 强度 × {args.n} 局 × sims={args.sims}")
    t0 = time.time()
    for scale in prior_scales:
        results = [_play_with_prior_strength(args.sims, scale, s, args.initial_p)
                   for s in seeds[:args.n]]
        dwr = sum(1 for r in results if r["winner"] == "defender") / len(results)
        ci = 1.96 * math.sqrt(dwr * (1 - dwr) / len(results))
        grid_results.append({"prior_scale": scale, "n": args.n, "dwr": dwr, "dwr_ci": ci})
        print(f"  prior_scale={scale:.1f} | DWR={dwr*100:5.1f}% ± {ci*100:4.1f}%")
    elapsed = time.time() - t0
    print(f"\n[D] 总耗时 {elapsed:.1f}s")

    # 诊断
    no_prior = grid_results[0]["dwr"]
    strong_prior = grid_results[-1]["dwr"]
    delta = strong_prior - no_prior
    print(f"\n[D] 诊断：")
    if delta < -0.05:
        print(f"  [!] strong prior vs no_prior DWR delta = {delta*100:+.1f}pp -> prior 注入显著降低胜率")
        print(f"      这支持假设 A：prior 偏差是高 sims 退化的主因")
    elif abs(delta) < 0.05:
        print(f"  [=] strong prior vs no_prior DWR delta = {delta*100:+.1f}pp -> prior 影响微弱")
    else:
        print(f"  [+] strong prior 反而提升 DWR delta = {delta*100:+.1f}pp")

    with open(out / "grid.json", "w") as f:
        json.dump({"results": grid_results, "sims": args.sims,
                   "initial_p": args.initial_p, "elapsed_sec": elapsed}, f, indent=2)
    print(f"\n[D] 完成。输出：{out}/grid.json")


if __name__ == "__main__":
    main()
