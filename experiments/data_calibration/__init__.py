"""数据校准模块。

从 NSL-KDD / CIC-IDS2017 / NF-UQ-NIDS 三个真实数据集提取博弈环境参数：
- 检测概率 detection_prob
- 攻击类别分布 attack_distribution
- 奖励缩放因子

运行：
    python -m experiments.data_calibration.calibrate

输出：
    experiments/data_calibration/calibration.json
"""

from experiments.data_calibration.calibrate import (
    calibrate_cic_ids2017,
    calibrate_nsl_kdd,
    calibrate_uq_nids,
    fuse_calibration,
    main,
)

__all__ = [
    "calibrate_nsl_kdd",
    "calibrate_cic_ids2017",
    "calibrate_uq_nids",
    "fuse_calibration",
    "main",
]
