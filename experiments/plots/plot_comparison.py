"""从实验结果生成对比图表。

支持：
- 单次实验 summary.json 的条形图（胜率、耗时、节点数）
- 多次实验的消融曲线（深度/模拟次数 vs 胜率）
- 多指标雷达图

运行：
    python -m experiments.plots.plot_comparison \\
        experiments/runs/main_20260729_143000/summary.json \\
        --output experiments/runs/main_20260729_143000/comparison.png

    python -m experiments.plots.plot_comparison \\
        --sweep-dir experiments/runs/ \\
        --metric win_rate \\
        --output experiments/runs/ablation_curve.png
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

# ---------------------------------------------------------------------------
# 懒加载 matplotlib（避免服务器无 GUI 时报错）
# ---------------------------------------------------------------------------

try:
    import matplotlib
    matplotlib.use("Agg")  # 非交互式后端
    import matplotlib.pyplot as plt
    import matplotlib.patches as mpatches
    PLOT_OK = True
except Exception as e:
    print(f"[WARN] matplotlib 不可用 ({e})，图表生成跳过")
    PLOT_OK = False


# ---------------------------------------------------------------------------
# 数据解析
# ---------------------------------------------------------------------------

def load_summary(path: Path) -> Dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def scan_runs(runs_dir: Path, pattern: str = "summary.json") -> Dict[str, Path]:
    """递归扫描目录，返回 name → summary.json 路径的映射。"""
    result = {}
    if not runs_dir.exists():
        return result
    for p in runs_dir.rglob("summary.json"):
        rel = p.parent.relative_to(runs_dir)
        result[str(rel)] = p
    return result


def parse_ablation_params(run_name: str) -> Optional[Dict]:
    """从实验目录名解析参数（如 depth_3, sims_200）。"""
    m = re.search(r"depth[_-]?(\d+)", run_name, re.IGNORECASE)
    d = int(m.group(1)) if m else None
    m = re.search(r"sims?[_-]?(\d+)", run_name, re.IGNORECASE)
    s = int(m.group(1)) if m else None
    m = re.search(r"ablation[_-]?(.*)", run_name, re.IGNORECASE)
    tag = m.group(1).strip("_") if m else run_name
    if d is None and s is None:
        return None
    return {"depth": d, "simulations": s, "tag": tag}


# ---------------------------------------------------------------------------
# 绘图函数
# ---------------------------------------------------------------------------

METRIC_LABELS = {
    "defender_win_rate":         "Defender Win Rate",
    "attacker_win_rate":         "Attacker Win Rate",
    "draw_rate":                 "Draw Rate",
    "avg_decision_sec":          "Avg Decision Time (s)",
    "std_decision_sec":          "Std Decision Time (s)",
    "avg_nodes_visited":         "Avg Nodes Visited",
    "avg_nodes_pruned":          "Avg Nodes Pruned",
    "pruning_rate":              "Pruning Rate",
    "avg_depth_reached":         "Avg Depth Reached",
    "avg_cumulative_attacker_reward": "Avg Attacker Reward",
    "avg_cumulative_defender_reward": "Avg Defender Reward",
}

METHOD_ORDER = ["minimax", "alpha_beta", "mcts", "mcts_prior"]
METHOD_COLORS = {
    "minimax":    "#2196F3",
    "alpha_beta": "#4CAF50",
    "mcts":       "#FF9800",
    "mcts_prior": "#E91E63",
}


def plot_bar(summary: Dict, metrics: List[str], output: Path) -> None:
    """条形图：每种方法在多个指标上的表现。"""
    if not PLOT_OK:
        return
    methods = list(summary.keys())
    n = len(metrics)
    fig, axes = plt.subplots(1, n, figsize=(4 * n, 5), squeeze=False)

    for col, metric in enumerate(metrics):
        ax = axes[0][col]
        values = [summary.get(m, {}).get(metric, 0) for m in methods]
        colors = [METHOD_COLORS.get(m, "#9E9E9E") for m in methods]
        bars = ax.bar(methods, values, color=colors, edgecolor="white", linewidth=0.5)
        ax.set_ylabel(metric.replace("_", " ").title())
        ax.set_title(METRIC_LABELS.get(metric, metric))
        ax.set_xticklabels(methods, rotation=30, ha="right")
        ax.tick_params(axis="both", labelsize=8)
        # 显示数值标签
        for bar, val in zip(bars, values):
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height(),
                    f"{val:.2f}", ha="center", va="bottom", fontsize=7)

    plt.tight_layout()
    output.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(output, dpi=150, bbox_inches="tight")
    print(f"[图表] 已保存: {output}")
    plt.close()


def plot_win_rate_comparison(summary: Dict, output: Path) -> None:
    """胜率对比图：defender_win_rate（越高越好）。"""
    if not PLOT_OK:
        return
    methods = list(summary.keys())
    rates   = [summary.get(m, {}).get("defender_win_rate", 0) for m in methods]
    colors  = [METHOD_COLORS.get(m, "#9E9E9E") for m in methods]

    fig, ax = plt.subplots(figsize=(8, 5))
    bars = ax.bar(methods, rates, color=colors, edgecolor="black", linewidth=0.5)

    ax.set_ylabel("Defender Win Rate", fontsize=12)
    ax.set_title("Defender Win Rate by Method", fontsize=14)
    ax.set_ylim(0, 1)
    ax.axhline(0.5, color="gray", linestyle="--", linewidth=1, label="random (0.5)")
    ax.legend()

    for bar, rate in zip(bars, rates):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.02,
                f"{rate:.2%}", ha="center", fontsize=10)

    plt.tight_layout()
    output.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(output, dpi=150, bbox_inches="tight")
    print(f"[图表] 已保存: {output}")
    plt.close()


def plot_ablation_curve(
    sweep_data: List[Dict],
    x_key: str,
    y_key: str,
    output: Path,
    xlabel: str = "",
    ylabel: str = "",
) -> None:
    """消融曲线：x=参数（depth/sims），y=胜率。"""
    if not PLOT_OK:
        return
    sweep_data = sorted(sweep_data, key=lambda d: d.get(x_key, 0))

    fig, ax = plt.subplots(figsize=(7, 5))
    for method in METHOD_ORDER:
        xs, ys = [], []
        for d in sweep_data:
            if method in d.get("methods", {}):
                xs.append(d.get(x_key, 0))
                ys.append(d["methods"][method].get(y_key, 0))
        if xs:
            ax.plot(xs, ys, "o-", label=method, color=METHOD_COLORS.get(method))

    ax.set_xlabel(xlabel or x_key, fontsize=11)
    ax.set_ylabel(ylabel or METRIC_LABELS.get(y_key, y_key), fontsize=11)
    ax.set_title(f"Ablation: {ylabel or y_key} vs {xlabel or x_key}", fontsize=12)
    ax.legend()
    ax.grid(True, alpha=0.3)
    plt.tight_layout()
    output.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(output, dpi=150, bbox_inches="tight")
    print(f"[图表] 已保存: {output}")
    plt.close()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="生成实验对比图表")
    parser.add_argument("summary",    type=str, nargs="?", help="summary.json 路径")
    parser.add_argument("--output",   type=str, default=None, help="输出图片路径")
    parser.add_argument("--metrics",  type=str, default="defender_win_rate,avg_decision_sec,avg_nodes_visited",
                        help="逗号分隔的指标列表")
    parser.add_argument("--sweep-dir", type=str, default=None,
                        help="扫描消融实验的根目录")
    parser.add_argument("--x-key",   type=str, default="depth", help="消融曲线 x 轴字段")
    parser.add_argument("--y-key",   type=str, default="defender_win_rate", help="消融曲线 y 轴指标")
    args = parser.parse_args()

    if not PLOT_OK:
        print("[ERROR] matplotlib 不可用，跳过图表生成")
        sys.exit(1)

    metrics = [m.strip() for m in args.metrics.split(",")]

    # 模式 1：单次实验 summary.json
    if args.summary:
        summary_path = Path(args.summary)
        if not summary_path.exists():
            print(f"[ERROR] 文件不存在: {summary_path}")
            sys.exit(1)
        summary = load_summary(summary_path)
        output  = Path(args.output) if args.output else summary_path.parent / "comparison.png"
        plot_win_rate_comparison(summary, output)
        plot_bar(summary, metrics, output.with_name("comparison_detail.png"))

    # 模式 2：扫描消融实验目录
    elif args.sweep_dir:
        runs_dir = Path(args.sweep_dir)
        runs = scan_runs(runs_dir)
        if not runs:
            print(f"[ERROR] 在 {runs_dir} 中未找到任何 summary.json")
            sys.exit(1)

        sweep_points: List[Dict] = []
        for name, path in sorted(runs.items()):
            params = parse_ablation_params(name)
            if params is None:
                continue
            summary = load_summary(path)
            point = {args.x_key: params.get(args.x_key, 0), "methods": summary, "name": name}
            sweep_points.append(point)

        if not sweep_points:
            print("[WARN] 未解析到有效的消融参数，跳过曲线图")
            sys.exit(0)

        output = Path(args.output) if args.output else runs_dir / "ablation_curve.png"
        plot_ablation_curve(sweep_points, args.x_key, args.y_key, output,
                            xlabel=f"{args.x_key}".title(),
                            ylabel=METRIC_LABELS.get(args.y_key, args.y_key))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
