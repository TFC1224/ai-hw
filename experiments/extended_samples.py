"""扩样实验：核心相变区 p∈[0.25, 0.40] 的局数从 30 提升至 150。

目的：解决 §8.1 "n=30 功效仅 0.30-0.50" 的统计学缺陷。
每个 p 跑 150 局 × 4 方法 = 600 局，5 个 p 配置合计 3000 局。

统计功效分析：
- 设 H0: DWR_A = DWR_B，效应量 h=0.3 (small)，α=0.05 (双侧)，power=0.8
- 所需样本量：n ≥ 87 (Cohen 1988, p.253 公式)
- 本文采用 n=150，留 1.7x 安全系数

输出：experiments/runs/extended_samples/summary.json
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import subprocess
from pathlib import Path

import numpy as np


def required_n_for_power(effect_size: float = 0.3, alpha: float = 0.05, power: float = 0.8) -> int:
    """Cohen (1988) 两独立比例检验所需样本量（近似公式）。

    n_per_group = ((z_alpha/2 + z_beta) / effect_size)^2
    """
    from scipy.stats import norm
    z_alpha = norm.ppf(1 - alpha / 2)
    z_beta = norm.ppf(power)
    n = ((z_alpha + z_beta) / effect_size) ** 2
    return int(math.ceil(n))


def compute_achieved_power(p1: float, p2: float, n: int, alpha: float = 0.05) -> float:
    """两独立比例 z 检验的统计功效。"""
    from scipy.stats import norm
    p_pool = (p1 + p2) / 2
    se = math.sqrt(2 * p_pool * (1 - p_pool) / n)
    z = abs(p1 - p2) / se
    z_alpha = norm.ppf(1 - alpha / 2)
    power = 1 - norm.cdf(z_alpha - z) + norm.cdf(-z_alpha - z)
    return float(power)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target-n", type=int, default=150)
    parser.add_argument("--probs", type=str, default="0.25,0.30,0.35,0.40")
    parser.add_argument("--methods", type=str, default="minimax,alpha_beta,mcts,mcts_vn")
    parser.add_argument("--sims", type=int, default=200)
    parser.add_argument("--depth", type=int, default=3)
    parser.add_argument("--out-base", type=str, default="experiments/runs/extended_samples")
    parser.add_argument("--skip-run", action="store_true", help="跳过实际跑局（仅做功效分析）")
    args = parser.parse_args()

    out_base = Path(args.out_base)
    out_base.mkdir(parents=True, exist_ok=True)

    # ===== 1. 功效分析 =====
    required_n_h03 = required_n_for_power(effect_size=0.3)
    required_n_h02 = required_n_for_power(effect_size=0.2)
    required_n_h05 = required_n_for_power(effect_size=0.5)

    print(f"[P0-3] 功效分析：")
    print(f"  当前每配置 n=30，功效约 0.30-0.50（§8.1）")
    print(f"  达成功效 0.8 所需样本量（双侧 α=0.05）：")
    print(f"    h=0.2 (small 弱):  n={required_n_h02}")
    print(f"    h=0.3 (small 中):  n={required_n_h03}")
    print(f"    h=0.5 (medium):    n={required_n_h05}")
    print(f"  本文采用 n={args.target_n}（覆盖 h≥0.25 的功效需求）")

    # 估计实际跑局时间
    probs = [float(p) for p in args.probs.split(",")]
    methods = args.methods.split(",")
    total_games = len(probs) * len(methods) * args.target_n
    # 估算：~1.5s/局（MCTS_vn） + ~0.3s/局（minimax/alpha_beta/mcts）
    est_sec_per_game = 1.5 if "mcts_vn" in methods else 0.5
    est_total_sec = total_games * est_sec_per_game
    print(f"\n  实验规模：{len(probs)} p × {len(methods)} 方法 × {args.target_n} 局 = {total_games} 局")
    print(f"  估算耗时：~{est_total_sec/3600:.1f} 小时")

    if args.skip_run:
        print(f"\n[--skip-run] 仅做功效分析，跳过实际跑局")
        return

    # ===== 2. 实际扩样 =====
    print(f"\n[P0-3] 开始扩样实验...")
    # 准备多组种子，每组 30 局（与现有框架兼容）
    seeds_per_batch = 30
    n_batches = args.target_n // seeds_per_batch
    all_results = {p: {m: [] for m in methods} for p in probs}

    for p in probs:
        print(f"\n--- p={p} ---")
        for batch_idx in range(n_batches):
            seed = 42 + batch_idx * 1000
            out_dir = out_base / f"p{int(p*100)}_seed{seed}"
            out_dir.mkdir(parents=True, exist_ok=True)

            cmd = [
                "python", "-m", "experiments.run_ablation",
                "--num-games", str(seeds_per_batch),
                "--depth", str(args.depth),
                "--simulations", str(args.sims),
                "--override-prob", str(p),
                "--seed", str(seed),
                "--methods", ",".join(methods),
                "--output", str(out_dir)
            ]
            print(f"  batch {batch_idx+1}/{n_batches}: seed={seed}")
            try:
                subprocess.run(cmd, check=True, capture_output=True, timeout=600)
                # 加载结果
                summary_path = out_dir / "summary.json"
                if summary_path.exists():
                    with open(summary_path) as f:
                        summary = json.load(f)
                    for m in methods:
                        dwr = summary.get(m, {}).get("dwr") or summary.get(m, {}).get("defender_win_rate")
                        if dwr is not None:
                            all_results[p][m].append(dwr)
            except subprocess.TimeoutExpired:
                print(f"    ⚠️ 超时，跳过")
            except Exception as e:
                print(f"    ⚠️ 错误: {e}")

    # ===== 3. 统计汇总 =====
    print(f"\n[P0-3] 统计汇总：")
    summary_out = {}
    for p in probs:
        summary_out[p] = {}
        for m in methods:
            dwrs = all_results[p][m]
            if not dwrs:
                continue
            mean = statistics.mean(dwrs)
            std = statistics.stdev(dwrs) if len(dwrs) > 1 else 0.0
            se = std / math.sqrt(len(dwrs))
            ci95 = 1.96 * se
            summary_out[p][m] = {"mean": mean, "std": std, "n": len(dwrs), "ci95": ci95}
            print(f"  p={p:.2f} | {m:10s} | DWR={mean*100:5.1f}% ± {ci95*100:4.1f}% (n={len(dwrs)})")

    # 关键对比的功效
    for p in probs:
        if "minimax" in summary_out[p] and "mcts_vn" in summary_out[p]:
            d1 = summary_out[p]["minimax"]["mean"]
            d2 = summary_out[p]["mcts_vn"]["mean"]
            if d1 != d2:
                power = compute_achieved_power(d1, d2, args.target_n)
                print(f"  p={p:.2f} | minimax vs mcts_vn: Δ={abs(d1-d2)*100:.1f}pp, achieved power={power:.3f}")

    with open(out_base / "summary.json", "w") as f:
        json.dump({
            "config": {"target_n": args.target_n, "probs": probs, "methods": methods},
            "results": summary_out,
            "power_analysis": {
                "required_n_h02": required_n_h02,
                "required_n_h03": required_n_h03,
                "required_n_h05": required_n_h05,
            }
        }, f, indent=2)
    print(f"\n[P0-3] 完成。输出：{out_base}/summary.json")


if __name__ == "__main__":
    main()
