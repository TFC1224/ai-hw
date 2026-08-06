"""Figure 5: MCTS 模拟次数扫描 (sims ∈ {100, 200, 400, 800, 1600})

展示 MCTS 和 MCTS+ValueNet 随模拟次数增加的 DWR 变化曲线。
核心发现:
- 价值网络在 sims ≤ 200 时有益（+10pp）
- 价值网络在 sims ≥ 800 时反而有害（-13pp 到 -20pp）
- 纯 MCTS 在 sims=1600 时达到 90% DWR（超过 Minimax）
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from experiments.figures._fonts import setup_cjk_fonts

# 字体配置（与 generate_figure4.py 保持一致）
setup_cjk_fonts(verbose=True)

_ROOT = Path(__file__).parent.parent.parent
_FIG_DIR = _ROOT / "experiments" / "figures"
_FIG_DIR.mkdir(parents=True, exist_ok=True)

# 颜色与样式（与 Figure 4 保持一致）
COLORS = {
    "mcts":         "#2A9D8F",
    "mcts_value_net": "#9B59B6",
}
METHOD_LABELS = {
    "mcts":           "MCTS (pure)",
    "mcts_value_net": "MCTS+ValueNet",
}
MARKERS = {
    "mcts":           "^",
    "mcts_value_net": "P",
}


def load_sims_sweep() -> dict:
    """加载 sims 扫描数据，支持 runs/ 和 runs/runs/ 两种路径（服务器端兼容性）。"""
    base_paths = [
        _ROOT / "experiments" / "runs" / "sims_sweep",
        _ROOT / "experiments" / "runs" / "runs" / "sims_sweep",
    ]

    sims_list = [100, 200, 400, 800, 1600]
    result = {"sims": [], "mcts_dwr": [], "valuenet_dwr": [],
              "mcts_time": [], "valuenet_time": []}

    for sims in sims_list:
        # 优先尝试 p040 路径，否则使用根路径
        candidates = []
        for base in base_paths:
            candidates.append(base / f"sims{sims}" / "p040" / "summary.json")
            candidates.append(base / f"sims{sims}" / "summary.json")

        data = None
        for path in candidates:
            if path.exists():
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
                break

        if data is None:
            print(f"[WARN] sims={sims}: no summary found")
            continue

        result["sims"].append(sims)
        result["mcts_dwr"].append(data["mcts"]["defender_win_rate"] * 100)
        result["valuenet_dwr"].append(data["mcts_value_net"]["defender_win_rate"] * 100)
        result["mcts_time"].append(data["mcts"]["avg_decision_sec"])
        result["valuenet_time"].append(data["mcts_value_net"]["avg_decision_sec"])

    return result


def plot_figure5():
    """Figure 5: 模拟次数扫描 — MCTS vs MCTS+ValueNet

    双轴图：左轴 DWR（%），右轴 决策时间（log scale）
    """
    data = load_sims_sweep()

    if not data["sims"]:
        print("[ERROR] 无 sims_sweep 数据，跳过 Figure 5")
        return

    fig, ax1 = plt.subplots(figsize=(10, 6))

    sims = data["sims"]
    mcts_dwr = data["mcts_dwr"]
    valuenet_dwr = data["valuenet_dwr"]

    # === 左轴：DWR ===
    ax1.plot(sims, mcts_dwr, marker=MARKERS["mcts"], color=COLORS["mcts"],
             label=METHOD_LABELS["mcts"], linewidth=2.5, markersize=11,
             markeredgecolor="white", markeredgewidth=1.5, zorder=3)

    ax1.plot(sims, valuenet_dwr, marker=MARKERS["mcts_value_net"],
             color=COLORS["mcts_value_net"],
             label=METHOD_LABELS["mcts_value_net"], linewidth=2.5,
             markersize=11, markeredgecolor="white", markeredgewidth=1.5,
             zorder=3)

    # 标注关键点
    for i, s in enumerate(sims):
        if abs(s - 200) < 1:
            ax1.annotate(f"+10pp\n(valuenet优势)",
                         xy=(s, valuenet_dwr[i]),
                         xytext=(s * 1.3, valuenet_dwr[i] + 5),
                         fontsize=8, color=COLORS["mcts_value_net"],
                         arrowprops=dict(arrowstyle="->",
                                         color=COLORS["mcts_value_net"], lw=1.2))
        if abs(s - 1600) < 1:
            ax1.annotate(f"90% DWR ⭐\n(纯MCTS反超)",
                         xy=(s, mcts_dwr[i]),
                         xytext=(s * 0.55, mcts_dwr[i] + 8),
                         fontsize=8, color=COLORS["mcts"],
                         arrowprops=dict(arrowstyle="->",
                                         color=COLORS["mcts"], lw=1.2))
        if abs(s - 800) < 1:
            ax1.annotate(f"价值网络\n开始有害",
                         xy=(s, valuenet_dwr[i]),
                         xytext=(s * 1.15, valuenet_dwr[i] - 12),
                         fontsize=8, color=COLORS["mcts_value_net"],
                         arrowprops=dict(arrowstyle="->",
                                         color=COLORS["mcts_value_net"], lw=1.2))

    # 参考线
    ax1.axhline(50, color="gray", lw=0.8, ls="--", alpha=0.4, label="50% baseline")
    ax1.axvline(200, color="gray", lw=0.8, ls=":", alpha=0.3)
    ax1.text(200, 95, "sims=200\n(标准配置)", fontsize=8, color="gray",
             ha="center")

    ax1.set_xlabel("MCTS Simulations (log scale)", fontsize=12)
    ax1.set_ylabel("Defender Win Rate (%)", fontsize=12, color="black")
    ax1.set_xscale("log")
    ax1.set_ylim(40, 100)
    ax1.set_xticks(sims)
    ax1.set_xticklabels([str(s) for s in sims])
    ax1.grid(alpha=0.3, ls="--", which="both")

    # === 右轴：决策时间 ===
    ax2 = ax1.twinx()
    mcts_time = data["mcts_time"]
    valuenet_time = data["valuenet_time"]

    ax2.plot(sims, mcts_time, marker="o", color=COLORS["mcts"],
             linestyle=":", linewidth=1.5, alpha=0.5, markersize=8)
    ax2.plot(sims, valuenet_time, marker="o", color=COLORS["mcts_value_net"],
             linestyle=":", linewidth=1.5, alpha=0.5, markersize=8)

    ax2.set_ylabel("Decision Time (s)", fontsize=12, color="gray")
    ax2.set_yscale("log")
    ax2.set_ylim(0.1, 30)

    # 合并图例
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1, labels1, loc="upper left", fontsize=10, framealpha=0.95)

    fig.tight_layout()
    out = _FIG_DIR / "figure5_sims_sweep.png"
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"[OK] Figure 5 → {out}")


if __name__ == "__main__":
    plot_figure5()
    print("Done. Generated: figure5_sims_sweep.png")
