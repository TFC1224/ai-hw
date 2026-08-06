"""Figure 6: 多种子稳健性箱线图 + 深度消融矩阵热力图

(a) 三种子箱线图：4 种方法在 p=0.40 下的 DWR 分布
(b) 深度消融热力图：d × p 矩阵 → DWR（4 种方法各一个子图）
"""

from __future__ import annotations

import json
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

# 颜色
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


def _find_summary_file(*candidates) -> dict | None:
    """在多个候选路径中找到第一个存在的 summary.json。"""
    for cand in candidates:
        if cand.exists():
            try:
                with open(cand, encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                print(f"[WARN] Failed to load {cand}: {e}")
                continue
    return None


def load_three_seeds_p040() -> dict:
    """加载三种子在 p=0.40 的数据。"""
    runs_root = _ROOT / "experiments" / "runs"
    candidates_roots = [runs_root, runs_root / "runs"]

    seeds_data = {}
    for seed in [42, 123, 456]:
        for root in candidates_roots:
            seed_dir = root / f"multi_seed_{seed}"
            if (seed_dir / "p040" / "summary.json").exists():
                seeds_data[seed] = json.load(
                    open(seed_dir / "p040" / "summary.json", encoding="utf-8"))
                break

    return seeds_data


def load_depth_matrix() -> dict:
    """加载深度 × p 矩阵数据。

    返回结构: {method: {depth: {p: dwr_percent}}}
    """
    runs_root = _ROOT / "experiments" / "runs"
    candidates_roots = [runs_root, runs_root / "runs"]

    matrix = {m: {2: {}, 3: {}, 4: {}} for m in COLORS.keys()}

    # d=2: ablation_3d/d2_s800_p040/p040
    for root in candidates_roots:
        for sub in ["ablation_3d"]:
            p040_path = root / sub / "d2_s800_p040" / "p040" / "summary.json"
            data = _find_summary_file(p040_path)
            if data:
                for m in COLORS.keys():
                    if m in data:
                        matrix[m][2][0.40] = data[m]["defender_win_rate"] * 100
                break

    # d=4: ablation_3d/d4_s200_p020/p020
    for root in candidates_roots:
        for sub in ["ablation_3d"]:
            p020_path = root / sub / "d4_s200_p020" / "p020" / "summary.json"
            data = _find_summary_file(p020_path)
            if data:
                for m in COLORS.keys():
                    if m in data:
                        matrix[m][4][0.20] = data[m]["defender_win_rate"] * 100
                break

    # d=3: 从主扫和多种子补全
    # p=0.20, 0.30, 0.40, 0.60 取三种子的均值

    # 主扫 (seed=42)
    main_path = None
    for root in candidates_roots:
        for p_dir in ["p020", "p030", "p040", "p060"]:
            full = root / "detection_prob_sweep" / p_dir / "summary.json"
            if full.exists():
                main_path = root / "detection_prob_sweep"
                break
        if main_path:
            break

    p_values = [0.20, 0.30, 0.40, 0.60]

    # 三种子均值
    p_seeds = {p: {} for p in p_values}  # {p: {method: [dwr_per_seed]}}

    for p in p_values:
        pkey = f"p{int(p*100):03d}"
        seeds_dwr = {m: [] for m in COLORS.keys()}

        # seed=42 (主扫)
        if main_path:
            p_path = main_path / pkey / "summary.json"
            data = _find_summary_file(p_path)
            if data:
                for m in COLORS.keys():
                    if m in data:
                        seeds_dwr[m].append(data[m]["defender_win_rate"] * 100)

        # seed=42 / 123 / 456 (multi_seed)
        for seed in [42, 123, 456]:
            for root in candidates_roots:
                seed_dir = root / f"multi_seed_{seed}"
                p_path = seed_dir / pkey / "summary.json"
                data = _find_summary_file(p_path)
                if data:
                    for m in COLORS.keys():
                        if m in data:
                            seeds_dwr[m].append(data[m]["defender_win_rate"] * 100)
                    break

        for m in COLORS.keys():
            if seeds_dwr[m]:
                p_seeds[p][m] = np.mean(seeds_dwr[m])

    # 填入 d=3
    for m in COLORS.keys():
        for p in p_values:
            if p in p_seeds and m in p_seeds[p]:
                matrix[m][3][p] = p_seeds[p][m]

    return matrix


def plot_figure6():
    """Figure 6: 多种子箱线图 + 深度消融矩阵。"""
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))

    # === 左上：三种子在 p=0.40 下的箱线图 ===
    ax = axes[0, 0]
    seeds_data = load_three_seeds_p040()

    if seeds_data and len(seeds_data) >= 2:
        methods = list(COLORS.keys())
        seeds_list = sorted(seeds_data.keys())

        box_data = {m: [] for m in methods}
        for seed in seeds_list:
            for m in methods:
                if m in seeds_data[seed]:
                    box_data[m].append(seeds_data[seed][m]["defender_win_rate"] * 100)

        positions = np.arange(len(methods))
        bp = ax.boxplot([box_data[m] for m in methods],
                        positions=positions, widths=0.55,
                        patch_artist=True, showmeans=True,
                        meanprops=dict(marker="D", markerfacecolor="white",
                                       markeredgecolor="black", markersize=8))

        for patch, method in zip(bp["boxes"], methods):
            patch.set_facecolor(COLORS[method])
            patch.set_alpha(0.7)
            patch.set_edgecolor("black")

        # 散点叠加
        for i, m in enumerate(methods):
            xs = [i] * len(box_data[m])
            ax.scatter(xs, box_data[m], color="white", edgecolor=COLORS[m],
                       s=100, zorder=5, linewidth=1.5)
            # 添加数值标签
            for j, v in enumerate(box_data[m]):
                ax.text(i + 0.25, v, f"{v:.0f}", fontsize=8,
                        ha="left", va="center", color="black")

        ax.set_xticks(positions)
        ax.set_xticklabels([METHOD_LABELS[m] for m in methods],
                            fontsize=10, rotation=15)
        ax.set_ylabel("Defender Win Rate (%)", fontsize=11)
        ax.set_title("(a) Multi-Seed Boxplot (p=0.40)",
                     fontsize=12, fontweight="bold")
        ax.set_ylim(50, 100)
        ax.yaxis.set_major_formatter(plt.matplotlib.ticker.PercentFormatter(decimals=0))
        ax.grid(axis="y", alpha=0.3, ls="--")

        # 添加总体均值
        for i, m in enumerate(methods):
            mean_val = np.mean(box_data[m])
            std_val = np.std(box_data[m])
            ax.text(i, 53, f"μ={mean_val:.1f}\nσ={std_val:.1f}",
                    ha="center", fontsize=8, color="black",
                    bbox=dict(boxstyle="round,pad=0.3",
                              facecolor=COLORS[m], alpha=0.2))
    else:
        ax.text(0.5, 0.5, "Multi-seed data unavailable",
                ha="center", va="center", transform=ax.transAxes)
        ax.set_title("(a) Multi-Seed Boxplot (p=0.40)", fontsize=12)

    # === 右上：d=3 时 sims vs ValueNet 优势 ===
    ax = axes[0, 1]
    # (复用 sims 扫描数据)
    try:
        from experiments.figures.generate_figure5 import load_sims_sweep
        sims_data = load_sims_sweep()
        sims = sims_data["sims"]
        delta = [v - m for v, m in zip(sims_data["valuenet_dwr"],
                                        sims_data["mcts_dwr"])]

        colors_bar = ["#2ca02c" if d >= 0 else "#d62728" for d in delta]
        bars = ax.bar(range(len(sims)), delta, color=colors_bar,
                      alpha=0.85, edgecolor="white", linewidth=1.5)

        for bar, d in zip(bars, delta):
            sign = "+" if d >= 0 else ""
            ax.text(bar.get_x() + bar.get_width() / 2,
                    bar.get_height() + (0.5 if d >= 0 else -2),
                    f"{sign}{d:.0f}pp", ha="center",
                    va="bottom" if d >= 0 else "top",
                    fontsize=10, fontweight="bold")

        ax.axhline(0, color="black", lw=1)
        ax.set_xticks(range(len(sims)))
        ax.set_xticklabels([str(s) for s in sims])
        ax.set_xlabel("MCTS Simulations", fontsize=11)
        ax.set_ylabel("Δ DWR: ValueNet - MCTS (pp)", fontsize=11)
        ax.set_title("(b) ValueNet Gain over MCTS vs sims",
                     fontsize=12, fontweight="bold")
        ax.grid(axis="y", alpha=0.3, ls="--")

        # 分隔线：sims=400 是临界点
        ax.axvline(2.5, color="gray", lw=1, ls=":", alpha=0.5)
        ax.text(2.5, ax.get_ylim()[1] * 0.9, " 临界点\n sims=400",
                fontsize=8, color="gray", ha="left")
    except Exception as e:
        ax.text(0.5, 0.5, f"sims_sweep data unavailable\n{e}",
                ha="center", va="center", transform=ax.transAxes)
        ax.set_title("(b) ValueNet Gain over MCTS vs sims",
                     fontsize=12, fontweight="bold")

    # === 下半部分：深度消融热力图 ===
    matrix = load_depth_matrix()

    # 准备热力图数据
    # x 轴: p ∈ {0.20, 0.30, 0.40, 0.60}
    # y 轴: d ∈ {2, 3, 4}
    p_axis = [0.20, 0.30, 0.40, 0.60]
    d_axis = [2, 3, 4]

    # 简化：只画 minimax 和 alpha_beta 的热力图
    for idx, method in enumerate(["minimax", "alpha_beta"]):
        if idx == 0:
            ax = axes[1, 0]
        elif idx == 1:
            ax = axes[1, 1]
        # 如果只有一个 method，跳过第二个子图
        if idx >= 2:
            break

        # 构建矩阵
        grid = np.full((len(d_axis), len(p_axis)), np.nan)
        for j, d in enumerate(d_axis):
            for k, p in enumerate(p_axis):
                val = matrix.get(method, {}).get(d, {}).get(p)
                if val is not None:
                    grid[j, k] = val

        # 绘制热力图
        im = ax.imshow(grid, cmap="RdYlGn", vmin=0, vmax=100,
                       aspect="auto", origin="lower")

        # 标注每个单元格
        for j in range(len(d_axis)):
            for k in range(len(p_axis)):
                val = grid[j, k]
                if not np.isnan(val):
                    text_color = "white" if val < 40 or val > 80 else "black"
                    ax.text(k, j, f"{val:.0f}",
                            ha="center", va="center",
                            fontsize=10, fontweight="bold",
                            color=text_color)
                else:
                    ax.text(k, j, "—", ha="center", va="center",
                            fontsize=10, color="gray")

        ax.set_xticks(range(len(p_axis)))
        ax.set_xticklabels([f"p={p}" for p in p_axis], fontsize=9)
        ax.set_yticks(range(len(d_axis)))
        ax.set_yticklabels([f"d={d}" for d in d_axis], fontsize=9)
        ax.set_xlabel("Detection Probability", fontsize=10)
        ax.set_ylabel("Search Depth", fontsize=10)
        ax.set_title(f"({chr(ord('c') + idx)}) {METHOD_LABELS[method]}",
                     fontsize=12, fontweight="bold")

        # 标识"相变点"
        for j, d in enumerate(d_axis):
            for k, p in enumerate(p_axis):
                if 0.30 <= p <= 0.40:
                    ax.add_patch(plt.Rectangle((k - 0.5, j - 0.5), 1, 1,
                                               fill=False, edgecolor="blue",
                                               lw=2, ls="--", alpha=0.5))

    fig.tight_layout()
    out = _FIG_DIR / "figure6_robustness_depth.png"
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"[OK] Figure 6 → {out}")


if __name__ == "__main__":
    plot_figure6()
    print("Done. Generated: figure6_robustness_depth.png")
