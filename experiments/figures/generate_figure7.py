"""Figure 7: 综合决策仪表盘与场景推荐矩阵

(a) 决策仪表盘：8 个场景维度的最优算法雷达图
(b) 场景-算法推荐矩阵表格（带颜色标识）
(c) 决策树流程图：根据 IDS 部署约束选择算法的决策路径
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


COLORS = {
    "minimax":         "#E63946",
    "alpha_beta":      "#457B9D",
    "mcts":            "#2A9D8F",
    "mcts_value_net":  "#9B59B6",
    "mcts_pure":       "#2A9D8F",
}

# 用于雷达图显示的颜色映射
RADAR_COLORS = {
    "Minimax": "#E63946",
    "α-β": "#457B9D",
    "MCTS": "#2A9D8F",
    "MCTS+ValueNet": "#9B59B6",
}


def plot_figure7():
    """Figure 7: 综合决策仪表盘。

    上半部分：场景推荐矩阵（热力图形式）
    下半部分：决策树流程图
    """

    # ========== 数据准备 ==========
    # 场景推荐矩阵：每个场景对应最优算法
    scenarios = [
        # (场景名, [算法指标], 推荐算法, 推荐颜色)
        ("Financial IDS",                "p≥0.60",  "Minimax",      COLORS["minimax"]),
        ("High Adversarial",             "p≥0.60",  "Minimax",      COLORS["minimax"]),
        ("Real-time (< 0.5s)",           "any",      "α-β",          COLORS["alpha_beta"]),
        ("Ultra Fast (< 0.1s)",          "d=2",      "α-β (d=2)",    COLORS["alpha_beta"]),
        ("Deep Game (d≥4)",              "any",      "α-β",          COLORS["alpha_beta"]),
        ("Phase Window p∈[0.25,0.40]",   "sims≤200", "ValueNet",     COLORS["mcts_value_net"]),
        ("High Compute (sims≥800)",      "p=0.40",   "Pure MCTS",    COLORS["mcts"]),
        ("Robustness Priority",          "any",      "Pure MCTS",    COLORS["mcts"]),
        ("Low Detection (p≤0.20)",       "p≤0.20",   "Upgrade IDS!", "#FF6B35"),
    ]

    # ========== (a) 场景推荐矩阵（上半部分） ==========
    fig = plt.figure(figsize=(14, 10))

    # 子图 1：场景-算法推荐矩阵（带性能指标）
    ax1 = plt.subplot(2, 2, 1)

    # 表格数据
    table_data = []
    for name, constraint, rec, _ in scenarios:
        table_data.append([name, constraint, rec])

    table = ax1.table(cellText=table_data,
                       colLabels=["Scenario", "Constraint", "Recommended"],
                       cellLoc="left",
                       loc="center",
                       colWidths=[0.4, 0.25, 0.35])
    table.auto_set_font_size(False)
    table.set_fontsize(9)
    table.scale(1, 1.6)

    # 表格样式
    for i in range(len(scenarios) + 1):
        for j in range(3):
            cell = table[(i, j)]
            if i == 0:
                cell.set_facecolor("#2C3E50")
                cell.set_text_props(color="white", weight="bold")
            else:
                # 根据推荐算法着色
                color_name = scenarios[i - 1][3]
                if i % 2 == 0:
                    cell.set_facecolor("#F8F9FA")
                cell.set_text_props(color="black")
                if j == 2:
                    cell.set_facecolor(color_name)
                    cell.set_text_props(color="white", weight="bold")

    ax1.axis("off")
    ax1.set_title("(a) Decision Matrix — Algorithm Selection by Scenario",
                  fontsize=12, fontweight="bold", pad=10)

    # ========== (b) 雷达图：4 种方法在 5 维度的表现 ==========
    ax2 = plt.subplot(2, 2, 2, projection="polar")

    # 5 个评估维度（归一化到 0-100）
    dimensions = ["DWR", "Speed", "Robustness", "Scalability", "Simplicity"]
    angles = np.linspace(0, 2 * np.pi, len(dimensions), endpoint=False).tolist()
    angles += angles[:1]  # 闭合

    # 各方法得分（基于 3,060 局实验数据主观评定）
    # 维度: DWR(p=0.40), Speed(1/time), Robustness(1/std), Scalability(d), Simplicity(主观)
    method_scores = {
        "Minimax":      [86.7, 50,  85, 30, 50],   # 胜率高、稳健，但节点多且慢
        "α-β":          [81.1, 95,  70, 90, 75],   # 速度极快、稳健
        "MCTS":         [71.1, 80,  95, 85, 90],   # 速度中等、最稳健
        "MCTS+ValueNet":[74.4, 30,  60, 50, 40],   # 速度最慢、波动大
    }

    for method, scores in method_scores.items():
        scores_closed = scores + scores[:1]
        color = RADAR_COLORS.get(method, "#888888")
        ax2.plot(angles, scores_closed, marker="o", linewidth=2,
                 color=color,
                 label=method)
        ax2.fill(angles, scores_closed, alpha=0.15,
                 color=color)

    ax2.set_xticks(angles[:-1])
    ax2.set_xticklabels(dimensions, fontsize=10)
    ax2.set_ylim(0, 100)
    ax2.set_yticks([25, 50, 75, 100])
    ax2.set_yticklabels(["25", "50", "75", "100"], fontsize=8, color="gray")
    ax2.grid(linestyle="--", alpha=0.5)
    ax2.legend(loc="upper right", bbox_to_anchor=(1.3, 1.1), fontsize=9)
    ax2.set_title("(b) Algorithm Comparison Radar (5 dimensions)",
                  fontsize=12, fontweight="bold", pad=20)

    # ========== (c) 决策树流程图（下半部分左侧） ==========
    ax3 = plt.subplot(2, 1, 2)
    ax3.axis("off")
    ax3.set_xlim(0, 14)
    ax3.set_ylim(0, 6)
    ax3.set_title("(c) Algorithm Selection Decision Tree",
                  fontsize=12, fontweight="bold", pad=10)

    # 决策树节点定义
    boxes = [
        # (x, y, w, h, text, color, fontsize)
        (6.0, 5.2, 2.0, 0.5, "IDS Algorithm Selection", "#2C3E50", 11),
        (4.0, 4.3, 2.0, 0.5, "Real-time\n< 0.5s?", "#ECF0F1", 10),
        (0.5, 4.3, 2.0, 0.5, "Deep Game\nd≥4?", "#ECF0F1", 10),
        (7.5, 4.3, 2.0, 0.5, "Low Detection\np≤0.20?", "#ECF0F1", 10),
        (10.5, 4.3, 2.5, 0.5, "High Compute\nsims≥800?", "#ECF0F1", 10),

        # 第二层（决策结果）
        (3.5, 3.1, 2.0, 0.5, "α-β\n(0.19s)", "#457B9D", 11),       # 实时性
        (0.0, 3.1, 2.0, 0.5, "α-β\n(唯一可行)", "#457B9D", 10),   # 深博弈
        (7.0, 3.1, 2.5, 0.5, "Upgrade IDS first!\n(算法无法挽救)", "#FF6B35", 10),
        (10.0, 3.1, 2.5, 0.5, "Pure MCTS\n(sims≥1600, 90%)", "#2A9D8F", 11),

        # 第三层
        (3.0, 1.9, 2.5, 0.5, "Phase Window?\np∈[0.25,0.40]", "#ECF0F1", 9),
        (-0.2, 1.9, 2.5, 0.5, "Otherwise?\nNormal Case", "#ECF0F1", 9),
        (6.5, 1.9, 2.5, 0.5, "Phase Window?\np∈[0.25,0.40]", "#ECF0F1", 9),

        # 第四层（最终推荐）
        (2.5, 0.7, 2.5, 0.5, "MCTS+ValueNet\n(sims≤200)", "#9B59B6", 10),
        (-0.2, 0.7, 2.5, 0.5, "Minimax\n(胜率第一)", "#E63946", 10),
        (6.5, 0.7, 2.5, 0.5, "MCTS+ValueNet\n(相变窗口)", "#9B59B6", 10),
        (10.0, 0.7, 2.5, 0.5, "Pure MCTS\n(稳定)", "#2A9D8F", 10),
    ]

    # 字体颜色处理
    for (x, y, w, h, text, color, fs) in boxes:
        text_color = "white" if color in ["#2C3E50", "#E63946", "#457B9D",
                                            "#2A9D8F", "#9B59B6", "#FF6B35"] else "black"
        rect = plt.Rectangle((x, y), w, h, facecolor=color,
                              edgecolor="black", linewidth=1.5, alpha=0.9)
        ax3.add_patch(rect)
        ax3.text(x + w / 2, y + h / 2, text, ha="center", va="center",
                 fontsize=fs, color=text_color, weight="bold")

    # 连接线（简化版）
    arrows = [
        # 根→中间决策
        ((7.0, 5.2), (5.0, 4.8)),
        ((7.0, 5.2), (1.5, 4.8)),
        ((7.0, 5.2), (8.5, 4.8)),
        ((7.0, 5.2), (11.75, 4.8)),
        # 实时性决策 → α-β
        ((4.5, 4.3), (4.5, 3.6)),
        # 深博弈决策 → α-β
        ((1.5, 4.3), (1.0, 3.6)),
        # 低检测 → Upgrade
        ((8.5, 4.3), (8.25, 3.6)),
        # 高计算 → Pure MCTS
        ((11.75, 4.3), (11.25, 3.6)),
        # α-β → 二级决策 (Phase Window?)
        ((4.0, 3.1), (3.75, 2.4)),
        # α-β → Otherwise
        ((4.0, 3.1), (1.05, 2.4)),
        # 同理右侧
        ((8.25, 3.1), (7.75, 2.4)),
        # Phase Window → MCTS+ValueNet
        ((3.75, 1.9), (3.75, 1.2)),
        # Otherwise → Minimax
        ((1.05, 1.9), (1.05, 1.2)),
        # Pure MCTS → Stable
        ((11.25, 3.1), (11.25, 1.2)),
        # Right Phase Window → ValueNet
        ((7.75, 1.9), (7.75, 1.2)),
    ]

    for (x1, y1), (x2, y2) in arrows:
        ax3.annotate("", xy=(x2, y2), xytext=(x1, y1),
                     arrowprops=dict(arrowstyle="->", color="gray", lw=1.5))

    # Yes/No 标签
    yes_no_labels = [
        ((4.7, 4.55), "Yes"),     # α-β path
        ((1.3, 4.55), "Yes"),
        ((8.25, 4.55), "Yes"),
        ((11.5, 4.55), "Yes"),
        ((5.0, 4.55), "No"),
        ((2.4, 4.55), "No"),
        ((8.7, 4.55), "No"),
        ((12.0, 4.55), "No"),
    ]

    for (x, y), label in yes_no_labels:
        ax3.text(x, y, label, fontsize=8, color="gray", style="italic")

    # 图例（改用文字标记避免 emoji 字体问题）
    legend_text = (
        "Legend:  [α-β] = Alpha-Beta    [M] = Minimax    [PM] = Pure MCTS    "
        "[VN] = MCTS+ValueNet    [UP] = Upgrade IDS"
    )
    ax3.text(7.0, 0.2, legend_text, ha="center", fontsize=9,
             bbox=dict(boxstyle="round,pad=0.5", facecolor="#F0F0F0"))

    fig.tight_layout()
    out = _FIG_DIR / "figure7_decision_dashboard.png"
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"[OK] Figure 7 → {out}")


if __name__ == "__main__":
    plot_figure7()
    print("Done. Generated: figure7_decision_dashboard.png")
