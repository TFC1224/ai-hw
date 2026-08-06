"""共享中文字体配置：清理 matplotlib 字体缓存，注册系统 CJK 字体并设置 sans-serif 兜底链。

用法：
    from experiments.figures._fonts import setup_cjk_fonts
    setup_cjk_fonts()
"""

from __future__ import annotations

import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.font_manager as fm
import matplotlib.pyplot as plt


# Windows / Linux / Mac 上的常用 CJK 字体，按优先级排列
_FONT_CANDIDATES = [
    r"C:\Windows\Fonts\SimHei.ttf",
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\NotoSansCJKsc-Regular.otf",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJKsc-Regular.otf",
    "/System/Library/Fonts/PingFang.ttc",
]


def _bust_font_cache() -> None:
    """清除 matplotlib 的字体缓存目录，强制下次 addfont 重建索引。"""
    cache_dir = getattr(fm, "get_cachedir", None)
    try:
        cache_root = Path(cache_dir()) if cache_dir else Path.home() / ".cache" / "matplotlib"
    except Exception:
        cache_root = Path.home() / ".cache" / "matplotlib"

    if not cache_root.exists():
        return

    for fname in os.listdir(cache_root):
        if fname.startswith("fontlist") and fname.endswith(".json"):
            try:
                (cache_root / fname).unlink()
            except OSError:
                pass

    try:
        fm._load_fontmanager(try_read_cache=False)
    except Exception:
        # 旧版 matplotlib 没有该 API；忽略
        pass


def setup_cjk_fonts(verbose: bool = False) -> str | None:
    """注册首个可用的 CJK 字体，并设置 sans-serif 兜底链。返回使用的字体路径或 None。"""
    _bust_font_cache()

    chosen_path: str | None = None
    chosen_name: str | None = None

    for fp in _FONT_CANDIDATES:
        if Path(fp).exists():
            try:
                fm.fontManager.addfont(fp)
                prop = fm.FontProperties(fname=fp)
                chosen_path = fp
                chosen_name = prop.get_name()
                break
            except Exception:
                continue

    # sans-serif 兜底链：先确保 CJK 字体优先；最末位留给 DejaVu Sans 以渲染 ASCII
    plt.rcParams["font.sans-serif"] = [
        "SimHei",
        "Microsoft YaHei",
        "Microsoft JhengHei",
        "PingFang SC",
        "PingFang TC",
        "Heiti SC",
        "Noto Sans CJK SC",
        "Noto Sans CJK JP",
        "WenQuanYi Micro Hei",
        "Source Han Sans CN",
        "Arial Unicode MS",
        "DejaVu Sans",
    ]
    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["axes.unicode_minus"] = False

    if verbose:
        if chosen_path:
            print(f"[字体] 使用 {chosen_path} ({chosen_name})")
        else:
            print("[字体] 未找到中文字体，使用 DejaVu Sans 回退")
    return chosen_path