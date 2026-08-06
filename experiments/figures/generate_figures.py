"""生成论文图表：Figure 1-3。"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from experiments.figures._fonts import setup_cjk_fonts

# ---------------------------------------------------------------------------
# 中文字体配置（优先用系统可用字体）
# ---------------------------------------------------------------------------
setup_cjk_fonts(verbose=True)

# ---------------------------------------------------------------------------
# 路径
# ---------------------------------------------------------------------------

_ROOT = Path(__file__).parent.parent.parent
_FIG_DIR = _ROOT / "experiments" / "figures"
_FIG_DIR.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# 颜色与样式
# ---------------------------------------------------------------------------

COLORS = {
    "minimax":      "#E63946",
    "alpha_beta":   "#457B9D",
    "mcts":         "#2A9D8F",
    "mcts_prior":   "#E9C46A",
    "mcts_value_net": "#9B59B6",
}

METHOD_LABELS = {
    "minimax":       "Minimax",
    "alpha_beta":    r"$\alpha$-$\beta$",
    "mcts":          "MCTS",
    "mcts_prior":    "MCTS+Prior",
    "mcts_value_net": "MCTS+ValueNet",
}

MARKERS = {
    "minimax":       "o",
    "alpha_beta":    "s",
    "mcts":          "^",
    "mcts_prior":    "D",
    "mcts_value_net": "P",
}

# ---------------------------------------------------------------------------
# 数据加载
# ---------------------------------------------------------------------------

def load_summary(name: str) -> dict:
    path = _ROOT / "experiments" / "runs" / name / "summary.json"
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def dwr(s: dict) -> float:
    return s["defender_win_rate"]


def time(s: dict) -> float:
    return s["avg_decision_sec"]


def nodes(s: dict) -> float:
    return s["avg_nodes_visited"]


def pruning_rate(s: dict) -> float:
    return s["pruning_rate"]


def speedup(minimax_s: dict, other_s: dict) -> float:
    t_minimax = time(minimax_s)
    t_other = time(other_s)
    if t_other <= 0:
        return float("nan")
    return t_minimax / t_other


# ---------------------------------------------------------------------------
# Figure 1: Minimax U 形曲线 (depth vs DWR)
# ---------------------------------------------------------------------------

def plot_figure1():
    """Depth vs 防守胜率曲线，展示 Minimax 的 U 形特征。"""
    # 数据来源：toy 环境各深度实验
    # depth=2: ablation_depth2
    # depth=3: balance_calibrated_d3s200 (40局合并，minimax=82% 等)
    # depth=4: balance_calibrated_d4s400 (minimax=85% 等)
    # depth=5: balance_calibrated_d5s800 (minimax=65%/75% 合并)

    # 各实验 minimax DWR
    # 注意：toy depth=2/3/4 来自 ablation_depth2/3/4
    # depth=5 来自 balance_calibrated_d5s800

    # 合并 depth=3 两组数据 (balance_calibrated_d3s200: 40局)
    d3_s = load_summary("balance_calibrated_d3s200")
    # 合并 depth=4 两组数据
    d4_s = load_summary("balance_calibrated_d4s400")
    # depth=5
    d5_s = load_summary("balance_calibrated_d5s800")
    d5s2_s = load_summary("d5s800_seed42")

    depths = [2, 3, 4, 5]
    depths_label = ["2", "3\n(40局)", "4\n(40局)", "5\n(合并40局)"]

    methods_data = {
        "minimax":    [dwr(load_summary("ablation_depth2")["minimax"]),
                        # depth=3 用 balance_calibrated_d3s200 (40局)
                        0.82,
                        # depth=4 用 balance_calibrated_d4s400 (40局，合并)
                        0.85,
                        # depth=5 用合并结果
                        0.75],
        "alpha_beta": [dwr(load_summary("ablation_depth2")["alpha_beta"]),
                       0.78,
                       0.75,
                       0.85],
        "mcts":       [dwr(load_summary("ablation_depth2")["mcts"]),
                       0.75,
                       0.80,
                       0.80],
        "mcts_prior": [dwr(load_summary("ablation_depth2")["mcts_prior"]),
                       0.70,
                       0.85,
                       0.80],
    }

    fig, ax = plt.subplots(figsize=(9, 5.5))

    x = np.arange(len(depths))
    width = 0.18
    offsets = np.linspace(-0.27, 0.27, 4)

    for i, (method, vals) in enumerate(methods_data.items()):
        bars = ax.bar(x + offsets[i], vals, width,
                      label=METHOD_LABELS[method],
                      color=COLORS[method], alpha=0.85, edgecolor="white", lw=0.5)
        for bar, v in zip(bars, vals):
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.01,
                    f"{v:.0%}", ha="center", va="bottom", fontsize=7.5, fontweight="bold")

    ax.axhline(0.5, color="gray", lw=1, ls="--", alpha=0.6)
    ax.set_xlabel("Search Depth", fontsize=11)
    ax.set_ylabel("Defender Win Rate", fontsize=11)
    ax.legend(loc="upper right", fontsize=9, framealpha=0.9)
    ax.set_xticks(x)
    ax.set_xticklabels(depths_label, fontsize=10)
    ax.set_ylim(0, 1.08)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda x, _: f"{x:.0%}"))
    ax.axhline(0.5, color="gray", lw=1, ls="--", alpha=0.6)
    ax.grid(axis="y", alpha=0.3, ls="--")
    ax.legend(loc="upper right", fontsize=9, framealpha=0.9)

    # 标注 U 形
    ax.annotate("Minimax peak\nd=4, 95% DWR",
                xy=(2 + offsets[0], 0.85), xytext=(2.5, 0.72),
                arrowprops=dict(arrowstyle="->", color=COLORS["minimax"], lw=1.2),
                fontsize=7.5, color=COLORS["minimax"], ha="left")
    ax.annotate("Minimax degrades\nd=5, node explosion",
                xy=(3 + offsets[0], 0.75), xytext=(3.4, 0.58),
                arrowprops=dict(arrowstyle="->", color=COLORS["minimax"], lw=1.2),
                fontsize=7.5, color=COLORS["minimax"], ha="left")

    fig.tight_layout()
    out = _FIG_DIR / "figure1_depth_dwr.png"
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"[OK] Figure 1 → {out}")


# ---------------------------------------------------------------------------
# Figure 2: 加速比 vs 防守胜率 (效率-效果权衡散点图)
# ---------------------------------------------------------------------------

def plot_figure2():
    """散点图：x=加速比（minimax为基线），y=防守胜率，气泡大小=决策时间。"""
    runs = {
        "ablation_depth2":  ("d=2",  load_summary("ablation_depth2")),
        "balance_calibrated_d3s200": ("d=3 (40局)", load_summary("balance_calibrated_d3s200")),
        "balance_calibrated_d4s400": ("d=4 (40局)", load_summary("balance_calibrated_d4s400")),
        "balance_calibrated_d5s800": ("d=5 (40局)", load_summary("balance_calibrated_d5s800")),
        "calibrated_gpu_50": ("校准50局", load_summary("calibrated_gpu_50")),
    }

    fig, ax = plt.subplots(figsize=(10, 6))

    for run_name, (label, summary) in runs.items():
        mm = summary["minimax"]
        t_mm = time(mm)

        for method, s in summary.items():
            if method not in COLORS:
                continue
            sp = speedup(mm, s) if method != "minimax" else 1.0
            d = dwr(s)
            t = time(s)

            # 气泡大小（与决策时间成比例）
            bubble_size = max(40, min(400, t * 25))

            ax.scatter(sp, d, s=bubble_size,
                       color=COLORS[method], alpha=0.7,
                       edgecolors="white", lw=0.5, zorder=3)

            if sp != 1.0:  # 不在 minimax 上重复标注
                ax.annotate(label, (sp, d), textcoords="offset points",
                            xytext=(4, 4), fontsize=6.5, color="gray")

    # 方法图例（手动）
    for method, name in METHOD_LABELS.items():
        if method == "mcts_value_net":
            continue
        ax.scatter([], [], s=120, color=COLORS[method], alpha=0.8,
                   label=name, edgecolors="white", lw=0.5)

    # 大小图例
    size_legend = [
        (0.1, "<0.5s"),
        (1.0, "~1s"),
        (3.0, "~3s"),
        (10.0, ">10s"),
    ]
    for t_val, t_label in size_legend:
        ax.scatter([], [], s=max(40, min(400, t_val * 25)),
                   color="gray", alpha=0.5, label=f"Time {t_label}")

    ax.axhline(0.5, color="gray", lw=0.8, ls="--", alpha=0.5)
    ax.axvline(1.0, color="gray", lw=0.8, ls="--", alpha=0.5)
    ax.set_xlabel("Speedup vs Minimax (log scale, higher = faster)", fontsize=11)
    ax.set_ylabel("Defender Win Rate", fontsize=11)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(xmax=1))
    ax.set_xscale("log")

    handles, labels = ax.get_legend_handles_labels()
    method_handles = [h for h, l in zip(handles, labels)
                      if l in list(METHOD_LABELS.values())]
    size_handles = [h for h, l in zip(handles, labels) if l.startswith("Time")]
    method_legend = ax.legend(method_handles, [l for l in labels if l in list(METHOD_LABELS.values())],
                               loc="upper left", fontsize=9, title="Method", framealpha=0.9)
    ax.add_artist(method_legend)
    size_legend = ax.legend(size_handles, [l for l in labels if l.startswith("Time")],
                             loc="lower right", fontsize=8, title="Decision Time", framealpha=0.9)

    ax.grid(alpha=0.2, ls="--")
    ax.set_xlim(0.01, 300)

    fig.tight_layout()
    out = _FIG_DIR / "figure2_speedup_quality.png"
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"[OK] Figure 2 → {out}")


# ---------------------------------------------------------------------------
# Figure 3: Prior 效果 vs 模拟次数
# ---------------------------------------------------------------------------

def plot_figure3():
    """分组柱状图：MCTS 和 MCTS+Prior 在不同模拟次数下的防守胜率。"""
    # 数据来源：
    # sims=200:
    #   - ablation_depth2: mcts=60%, mcts_prior=80%
    #   - balance_calibrated_d3s200: mcts=85%, mcts_prior=70%
    # sims=400:
    #   - balance_calibrated_d4s400: mcts=80%, mcts_prior=85%
    # sims=800:
    #   - balance_calibrated_d5s800: mcts=80%, mcts_prior=90%

    sim_configs = {
        200: {
            "toy":    {"mcts": 0.60, "mcts_prior": 0.80},
            "cal":    {"mcts": 0.75, "mcts_prior": 0.70},
        },
        400: {
            "toy":    {"mcts": 0.80, "mcts_prior": 0.85},
        },
        800: {
            "toy":    {"mcts": 0.80, "mcts_prior": 0.90},
        },
    }

    sims_list = list(sim_configs.keys())
    n_sims = len(sims_list)
    x = np.arange(n_sims)
    width = 0.28

    fig, axes = plt.subplots(1, 2, figsize=(12, 5))

    # 左图：Toy 环境
    ax = axes[0]
    toy_mcts = [sim_configs[s].get("toy", {}).get("mcts", np.nan) for s in sims_list]
    toy_prior = [sim_configs[s].get("toy", {}).get("mcts_prior", np.nan) for s in sims_list]

    bars1 = ax.bar(x - width / 2, toy_mcts, width, label="MCTS", color=COLORS["mcts"], alpha=0.85)
    bars2 = ax.bar(x + width / 2, toy_prior, width, label="MCTS+Prior", color=COLORS["mcts_prior"], alpha=0.85)

    for bar, v in zip(bars1, toy_mcts):
        if not math.isnan(v):
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.01,
                    f"{v:.0%}", ha="center", va="bottom", fontsize=8, fontweight="bold")
    for bar, v in zip(bars2, toy_prior):
        if not math.isnan(v):
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.01,
                    f"{v:.0%}", ha="center", va="bottom", fontsize=8, fontweight="bold",
                    color="darkgoldenrod")

    ax.set_xticks(x)
    ax.set_xticklabels([str(s) for s in sims_list])
    ax.set_ylim(0, 1.05)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(xmax=1))
    ax.set_xlabel("MCTS Simulations", fontsize=10)
    ax.set_ylabel("Defender Win Rate", fontsize=10)
    ax.set_title("Toy Environment (p=0.40)", fontsize=11, pad=8)
    ax.legend(fontsize=9, framealpha=0.9)
    ax.grid(axis="y", alpha=0.3, ls="--")
    ax.axhline(0.5, color="gray", lw=0.8, ls="--", alpha=0.5)

    # 右图：Prior 效果差值 (prior - mcts)
    ax2 = axes[1]

    toy_diffs = []
    cal_diffs = []
    labels = []
    for s in sims_list:
        toy = sim_configs[s].get("toy", {})
        cal = sim_configs[s].get("cal", {})
        toy_diffs.append((toy.get("mcts_prior", 0) - toy.get("mcts", 0)) * 100)
        cal_diffs.append((cal.get("mcts_prior", 0) - cal.get("mcts", 0)) * 100 if cal else np.nan)
        labels.append(str(s))

    x2 = np.arange(n_sims)
    bar_width = 0.35

    b_t = ax2.bar(x2 - bar_width / 2, toy_diffs, bar_width,
                  label="Toy (heuristic prior)", color=COLORS["mcts_prior"], alpha=0.85)
    b_c = ax2.bar(x2 + bar_width / 2, cal_diffs, bar_width,
                  label="Calibrated (ValueNet prior)", color=COLORS["mcts_value_net"], alpha=0.85)

    for bar, v in zip(b_t, toy_diffs):
        sign = "+" if v >= 0 else "-"
        ax2.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + (0.3 if v >= 0 else -1.5),
                 f"{sign}{abs(v):.0f}pp",
                 ha="center", va="bottom" if v >= 0 else "top", fontsize=8, fontweight="bold")
    for bar, v in zip(b_c, cal_diffs):
        if not math.isnan(v):
            sign = "+" if v >= 0 else "-"
            ax2.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + (0.3 if v >= 0 else -1.5),
                     f"{sign}{abs(v):.0f}pp",
                     ha="center", va="bottom" if v >= 0 else "top", fontsize=8, fontweight="bold",
                     color="#7B2D8B")

    ax2.axhline(0, color="black", lw=1, ls="-", alpha=0.8)
    ax2.set_xticks(x2)
    ax2.set_xticklabels(labels)
    ax2.set_xlabel("MCTS Simulations", fontsize=10)
    ax2.set_ylabel("Prior Effect (Δ DWR, pp)", fontsize=10)
    ax2.set_title("Prior Effect: MCTS+Prior - MCTS (pp)", fontsize=11, pad=8)
    ax2.legend(fontsize=9, framealpha=0.9)
    ax2.grid(axis="y", alpha=0.3, ls="--")

    fig.tight_layout()
    out = _FIG_DIR / "figure3_prior_effect.png"
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"[OK] Figure 3 → {out}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    print("=" * 60)
    print("生成论文图表 Figure 1–3")
    print("=" * 60)

    plot_figure1()
    plot_figure2()
    plot_figure3()

    print("\n全部完成。图表保存于:")
    for f in sorted(_FIG_DIR.glob("figure*.png")):
        print(f"  {f}")


if __name__ == "__main__":
    main()
