"""基于校准参数的 IntrusionGame 环境。

使用 experiments/data_calibration/calibration.json 中的真实检测概率和
攻击类别分布初始化博弈环境，保证实验参数来自真实数据。

使用方式：
    from experiments.env.calibrated_game import make_calibrated_game

    game = make_calibrated_game(seed=42)
    state = game.reset()
    # ... 正常博弈流程
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

from experiments.env.intrusion_game import IntrusionGame


# ---------------------------------------------------------------------------
# 路径
# ---------------------------------------------------------------------------

_PROJECT_ROOT = Path(__file__).parent.parent.parent
_CALIB_PATH   = _PROJECT_ROOT / "experiments" / "data_calibration" / "calibration.json"


# ---------------------------------------------------------------------------
# 加载校准参数
# ---------------------------------------------------------------------------

def load_calibration() -> dict:
    """读取 calibration.json，不存在时返回空 dict。"""
    if not _CALIB_PATH.exists():
        print(f"[WARN] calibration.json 不存在，使用默认参数: {_CALIB_PATH}")
        return {}
    with open(_CALIB_PATH, encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------------------
# CIC-IDS2017 / NSL-KDD 等原始类名 → IntrusionGame 支持的 4 个原型动作
# ---------------------------------------------------------------------------
# IntrusionGame.step() 只识别 4 类动作（scan / exploit / dos / exfil），
# 校准数据集中的类名（"DoS Hulk"、"DDoS" 等）必须先映射，否则攻击者收益恒为 0。
# 映射依据：MITRE ATT&CK + CIC-IDS2017 攻击语义。
# ---------------------------------------------------------------------------

_ATTACK_NAME_MAP = {
    # reconnaissance
    "PortScan":       "scan",
    "Portscan":       "scan",
    "probe":          "scan",
    # DoS / DDoS 全部归为 dos（造成服务不可用）
    "DoS Hulk":       "dos",
    "DoS GoldenEye":  "dos",
    "DoS slowloris":  "dos",
    "DoS Slowhttptest": "dos",
    "DoS Slowloris":  "dos",
    "DoS":            "dos",
    "DDoS":           "dos",
    "dos":            "dos",
    # exploit：远程代码/凭据/暴力破解
    "FTP-Patator":    "exploit",
    "SSH-Patator":    "exploit",
    "Web Attack":     "exploit",
    "Web Attack - Brute Force":   "exploit",
    "Web Attack - XSS":           "exploit",
    "Web Attack - Sql Injection": "exploit",
    "Infiltration":   "exploit",
    "Heartbleed":     "exploit",
    # exfil：数据外泄 / Botnet
    "Bot":            "exfil",
    "Botnet":         "exfil",
}


def _normalize_attack_categories(raw_cats: list[str]) -> list[str]:
    """将校准数据集中的攻击类名映射到 IntrusionGame 支持的 4 个原型。"""
    mapped: list[str] = []
    seen: set[str] = set()
    for c in raw_cats:
        key = _ATTACK_NAME_MAP.get(c, c)
        if key not in seen and key in ("scan", "exploit", "dos", "exfil"):
            mapped.append(key)
            seen.add(key)
    return mapped


# ---------------------------------------------------------------------------
# 默认攻击类别（calibration.json 不存在时使用）
# ---------------------------------------------------------------------------

_DEFAULT_ATTACK_CATEGORIES = ["scan", "exploit", "dos", "exfil"]


# ---------------------------------------------------------------------------
# 工厂函数
# ---------------------------------------------------------------------------

def make_calibrated_game(
    seed: Optional[int] = None,
    override_detection_prob: Optional[float] = None,
) -> IntrusionGame:
    """创建使用校准参数的 IntrusionGame 实例。

    Parameters
    ----------
    seed : int, optional
        随机种子。
    override_detection_prob : float, optional
        覆盖校准的检测概率（用于敏感性分析）。
    """
    calib = load_calibration()

    # 检测概率
    if override_detection_prob is not None:
        detection_prob = override_detection_prob
    else:
        detection_prob = calib.get("detection_prob", 0.23)

    # 攻击类别：从校准分布中提取 → 映射到 IntrusionGame 支持的 4 类
    excluded = {"Benign", "benign", "Normal", "normal"}
    if calib:
        dist = calib.get("primary_attack_distribution", {})
        raw_cats = [k for k in dist if k not in excluded]
        # 取分布权重最高的前 6 类
        raw_cats = sorted(raw_cats, key=lambda k: dist.get(k, 0), reverse=True)[:6]
        attack_cats = _normalize_attack_categories(raw_cats)
    else:
        attack_cats = list(_DEFAULT_ATTACK_CATEGORIES)

    if not attack_cats:
        attack_cats = list(_DEFAULT_ATTACK_CATEGORIES)

    print(f"[CalibratedGame] detection_prob={detection_prob:.4f}, "
          f"attack_categories={attack_cats} (from {len(raw_cats) if calib else 0} raw labels)")

    return IntrusionGame(
        detection_prob=float(detection_prob),
        attack_categories=attack_cats,
        seed=seed,
    )


__all__ = ["make_calibrated_game", "load_calibration"]
