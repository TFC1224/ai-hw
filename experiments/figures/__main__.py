"""生成 Figure 4 并在服务器端验证。"""
from pathlib import Path
import sys

# 添加项目根目录到 sys.path
ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(ROOT))

if __name__ == "__main__":
    from experiments.figures.generate_figure4 import plot_figure4
    plot_figure4()
    print("Done.")
