"""一次性生成所有论文图表（Figure 4-7）。

用法:
    python -m experiments.figures.generate_all
"""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(_ROOT))


def main():
    print("=" * 60)
    print("生成所有论文图表 (Figure 4-7)")
    print("=" * 60)

    # Figure 4 (已有)
    print("\n[1/4] Figure 4 — 检测概率扫描")
    from experiments.figures.generate_figure4 import main as fig4_main

    try:
        from experiments.figures.generate_figure4 import plot_figure4
        plot_figure4()
    except Exception as e:
        print(f"  [WARN] Figure 4 失败: {e}")

    # Figure 5
    print("\n[2/4] Figure 5 — 模拟次数扫描")
    try:
        from experiments.figures.generate_figure5 import plot_figure5
        plot_figure5()
    except Exception as e:
        print(f"  [WARN] Figure 5 失败: {e}")
        import traceback
        traceback.print_exc()

    # Figure 6
    print("\n[3/4] Figure 6 — 多种子稳健性 + 深度消融")
    try:
        from experiments.figures.generate_figure6 import plot_figure6
        plot_figure6()
    except Exception as e:
        print(f"  [WARN] Figure 6 失败: {e}")
        import traceback
        traceback.print_exc()

    # Figure 7
    print("\n[4/4] Figure 7 — 决策仪表盘与算法选择指南")
    try:
        from experiments.figures.generate_figure7 import plot_figure7
        plot_figure7()
    except Exception as e:
        print(f"  [WARN] Figure 7 失败: {e}")
        import traceback
        traceback.print_exc()

    print("\n" + "=" * 60)
    print("完成。所有图表保存于: experiments/figures/")
    print("=" * 60)

    from pathlib import Path
    fig_dir = _ROOT / "experiments" / "figures"
    for f in sorted(fig_dir.glob("figure*.png")):
        size_kb = f.stat().st_size // 1024
        print(f"  {f.name}  ({size_kb} KB)")


if __name__ == "__main__":
    main()
