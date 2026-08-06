"""生成论文图表：Figure 4 — 检测概率敏感性扫描综合图。"""

from __future__ import annotations

import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from experiments.figures._fonts import setup_cjk_fonts

setup_cjk_fonts(verbose=True)

_ROOT = Path(__file__).parent.parent.parent
_FIG_DIR = _ROOT / "experiments" / "figures"
_FIG_DIR.mkdir(parents=True, exist_ok=True)


COLORS = {
    "minimax":      "#E63946",
    "alpha_beta":   "#457B9D",
    "mcts":         "#2A9D8F",
    "mcts_value_net": "#9B59B6",
}

METHOD_LABELS = {
    "minimax":       "Minimax",
    "alpha_beta":    r"$\alpha$-$\beta$",
    "mcts":          "MCTS",
    "mcts_value_net": "MCTS+ValueNet",
}

MARKERS = {
    "minimax":        "o",
    "alpha_beta":     "s",
    "mcts":           "^",
    "mcts_value_net": "P",
}


def load_sweep(name: str) -> dict:
    path = _ROOT / "experiments" / "runs" / name / "sweep_summary.json"
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def extract_metric(sweep: dict, method: str, key: str, probs: list) -> list:
    vals = []
    for p in probs:
        pkey = f"p{int(round(p*100)):03d}"
        if pkey in sweep and method in sweep[pkey]:
            v = sweep[pkey][method].get(key, np.nan)
            if isinstance(v, list):
                v = v[0] if v else np.nan
            vals.append(v)
        else:
            vals.append(np.nan)
    return vals


def main_sweep():
    return load_sweep("detection_prob_sweep")


def fine_sweep():
    return load_sweep("detection_prob_sweep_fine")


def seed_456_sweep():
    return load_sweep("multi_seed_456")


def plot_figure4():
    """Figure 4: 检测概率扫描 — 三组合并视图"""
    main_data  = main_sweep()
    fine_data  = fine_sweep()
    s456_data  = seed_456_sweep()

    # 合并所有概率点（去重 + 排序）
    all_probs = set([0.10, 0.15, 0.20, 0.30, 0.40, 0.60, 0.80,
                     0.25, 0.35])
    main_probs_full = sorted([0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.60, 0.80])

    methods = ["minimax", "alpha_beta", "mcts", "mcts_value_net"]

    fig, axes = plt.subplots(2, 3, figsize=(18, 10))

    # ===== 第一行 =====
    # 左：DWR vs p (主扫, seed=42)
    ax = axes[0, 0]
    main_probs = [0.10, 0.15, 0.20, 0.30, 0.40, 0.60, 0.80]
    for m in methods:
        dwr = [main_data[f"p{int(p*100):03d}"][m]["defender_win_rate"] * 100 for p in main_probs]
        ax.plot(main_probs, dwr, marker=MARKERS[m], color=COLORS[m],
                label=METHOD_LABELS[m], linewidth=2, markersize=9)
    ax.axvline(0.40, color="gray", linestyle="--", alpha=0.5)
    ax.axhline(50, color="black", linestyle=":", alpha=0.3)
    ax.set_xlabel("Detection Probability (p)", fontsize=11)
    ax.set_ylabel("Defender Win Rate (%)", fontsize=11)
    ax.set_title("(a) Main Sweep (seed=42)", fontsize=12)
    ax.legend(loc="lower right", fontsize=9, framealpha=0.95)
    ax.grid(alpha=0.3, ls="--")
    ax.set_ylim(-5, 105)
    ax.set_xticks(main_probs)

    # 中：DWR 细扫 (仅扫描存在的 p)
    ax = axes[0, 1]
    fine_probs = sorted([p for p in [0.20, 0.25, 0.30, 0.35, 0.40]
                         if f"p{int(p*100):03d}" in fine_data])
    for m in methods:
        dwr = [fine_data[f"p{int(p*100):03d}"][m]["defender_win_rate"] * 100 for p in fine_probs]
        ax.plot(fine_probs, dwr, marker=MARKERS[m], color=COLORS[m],
                label=METHOD_LABELS[m], linewidth=2, markersize=9)
    ax.axvline(0.40, color="gray", linestyle="--", alpha=0.5)
    ax.axhline(50, color="black", linestyle=":", alpha=0.3)
    ax.set_xlabel("Detection Probability (p)", fontsize=11)
    ax.set_ylabel("Defender Win Rate (%)", fontsize=11)
    ax.set_title("(b) Fine Sweep (Phase Transition Zone)", fontsize=12)
    ax.legend(loc="lower right", fontsize=9, framealpha=0.95)
    ax.grid(alpha=0.3, ls="--")
    ax.set_ylim(-5, 105)
    if fine_probs:
        ax.set_xticks(fine_probs)

    # 右：种子一致性 (seed=42 vs seed=456 at p=0.20/0.30/0.40)
    ax = axes[0, 2]
    cmp_probs = [0.20, 0.30, 0.40]
    for m in methods:
        d42 = [main_data[f"p{int(p*100):03d}"][m]["defender_win_rate"] * 100 for p in cmp_probs]
        d456 = [s456_data[f"p{int(p*100):03d}"][m]["defender_win_rate"] * 100 for p in cmp_probs]
        x_pos = np.arange(len(cmp_probs))
        ax.plot(cmp_probs, d42, marker=MARKERS[m], color=COLORS[m], linestyle="-",
                label=f"{METHOD_LABELS[m]} (seed=42)", linewidth=2, markersize=9, alpha=0.7)
        ax.plot(cmp_probs, d456, marker=MARKERS[m], color=COLORS[m], linestyle="--",
                label=f"{METHOD_LABELS[m]} (seed=456)", linewidth=2, markersize=9, fillstyle="none")
    ax.axhline(50, color="black", linestyle=":", alpha=0.3)
    ax.set_xlabel("Detection Probability (p)", fontsize=11)
    ax.set_ylabel("Defender Win Rate (%)", fontsize=11)
    ax.set_title("(c) Seed Consistency Check", fontsize=12)
    ax.legend(loc="lower right", fontsize=7, framealpha=0.95, ncol=2)
    ax.grid(alpha=0.3, ls="--")
    ax.set_ylim(20, 100)
    ax.set_xticks(cmp_probs)

    # ===== 第二行 =====
    # 左：攻方累计收益 (主扫)
    ax = axes[1, 0]
    for m in methods:
        r = [main_data[f"p{int(p*100):03d}"][m]["avg_cumulative_attacker_reward"] for p in main_probs]
        ax.plot(main_probs, r, marker=MARKERS[m], color=COLORS[m],
                label=METHOD_LABELS[m], linewidth=2, markersize=9)
    ax.axhline(0, color="black", linestyle="-", alpha=0.5)
    ax.axvline(0.40, color="gray", linestyle="--", alpha=0.5)
    ax.set_xlabel("Detection Probability (p)", fontsize=11)
    ax.set_ylabel("Avg Attacker Cumulative Reward", fontsize=11)
    ax.set_title("(d) Attacker Reward (Main Sweep)", fontsize=12)
    ax.legend(loc="upper right", fontsize=9, framealpha=0.95)
    ax.grid(alpha=0.3, ls="--")
    ax.set_xticks(main_probs)

    # 中：决策时间 (主扫)
    ax = axes[1, 1]
    for m in methods:
        t = [main_data[f"p{int(p*100):03d}"][m]["avg_decision_sec"] for p in main_probs]
        ax.plot(main_probs, t, marker=MARKERS[m], color=COLORS[m],
                label=METHOD_LABELS[m], linewidth=2, markersize=9)
    ax.axvline(0.40, color="gray", linestyle="--", alpha=0.5)
    ax.set_xlabel("Detection Probability (p)", fontsize=11)
    ax.set_ylabel("Avg Decision Time (s)", fontsize=11)
    ax.set_title("(e) Computation Time (Main Sweep)", fontsize=12)
    ax.legend(loc="center right", fontsize=9, framealpha=0.95)
    ax.grid(alpha=0.3, ls="--")
    ax.set_xticks(main_probs)
    ax.set_yscale("log")

    # 右：mcts_value_net vs MCTS 差值（主扫，相变信号）
    ax = axes[1, 2]
    diffs = []
    for p in main_probs:
        v1 = main_data[f"p{int(p*100):03d}"]["mcts_value_net"]["defender_win_rate"] * 100
        v2 = main_data[f"p{int(p*100):03d}"]["mcts"]["defender_win_rate"] * 100
        diffs.append(v1 - v2)
    colors = ["#2ca02c" if d >= 0 else "#d62728" for d in diffs]
    bars = ax.bar(range(len(main_probs)), diffs, color=colors, alpha=0.8, edgecolor="white")
    for bar, d in zip(bars, diffs):
        sign = "+" if d >= 0 else ""
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + (0.3 if d >= 0 else -1.5),
                f"{sign}{d:.0f}pp", ha="center",
                va="bottom" if d >= 0 else "top", fontsize=9, fontweight="bold")
    ax.axhline(0, color="black", lw=1)
    ax.set_xticks(range(len(main_probs)))
    ax.set_xticklabels([f"{p:.2f}" for p in main_probs])
    ax.set_xlabel("Detection Probability (p)", fontsize=11)
    ax.set_ylabel("Δ DWR: ValueNet − MCTS (pp)", fontsize=11)
    ax.set_title("(f) ValueNet Gain over MCTS", fontsize=12)
    ax.grid(axis="y", alpha=0.3, ls="--")

    fig.tight_layout()
    out = _FIG_DIR / "figure4_detection_prob_sweep.png"
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"[OK] Figure 4 → {out}")


if __name__ == "__main__":
    plot_figure4()
