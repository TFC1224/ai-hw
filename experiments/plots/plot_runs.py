"""从 `experiments/runs/<run>/summary.json` 读取数据，绘制胜率 / 耗时 / 节点数柱状图。

依赖 matplotlib（如无则跳过）。
"""

from __future__ import annotations

import argparse
import json
import os
from typing import Dict


def _try_plot(summary: Dict[str, Dict[str, float]], out_dir: str) -> None:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:  # noqa: BLE001
        print("matplotlib not available, skip plotting.")
        return

    methods = list(summary.keys())
    win_rates = [summary[m]["win_rate"] for m in methods]
    times = [summary[m]["avg_decision_sec"] for m in methods]
    nodes = [summary[m]["avg_nodes_visited"] for m in methods]

    fig, axes = plt.subplots(1, 3, figsize=(15, 4))
    axes[0].bar(methods, win_rates)
    axes[0].set_title("Defender win rate")
    axes[0].set_ylabel("win rate")
    axes[0].set_ylim(0, 1)

    axes[1].bar(methods, times)
    axes[1].set_title("Avg decision time (s)")
    axes[1].set_ylabel("seconds")

    axes[2].bar(methods, nodes)
    axes[2].set_title("Avg nodes visited")
    axes[2].set_ylabel("nodes")
    axes[2].set_yscale("log")

    for ax in axes:
        ax.tick_params(axis="x", rotation=20)

    fig.tight_layout()
    out_path = os.path.join(out_dir, "ablation_summary.png")
    fig.savefig(out_path, dpi=150)
    print(f"saved figure to {out_path}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True, help="experiments/runs/<name>")
    args = parser.parse_args()
    summary_path = os.path.join(args.run, "summary.json")
    with open(summary_path, "r", encoding="utf-8") as f:
        summary = json.load(f)
    _try_plot(summary, args.run)


if __name__ == "__main__":
    main()
