"""从三个真实数据集校准博弈环境参数。

校准内容：
1. 检测概率 detection_prob：attack_ratio = 攻击流量占比
2. 攻击类别分布：用于动态构建 action space
3. 奖励缩放因子：用于统一不同数据集的收益尺度

输出：
  experiments/data_calibration/calibration.json

运行：
  python -m experiments.data_calibration.calibrate
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pandas as pd

# 让 Windows GBK 终端也能打印含特殊字符的标签
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.stderr.reconfigure(encoding='utf-8', errors='replace')

# 数据集根目录（相对于项目根目录）
DATA_ROOT = Path(__file__).parent.parent.parent / "data"

# 默认路径（已在本地准备好）
NSL_KDD_DIR = DATA_ROOT / "NSL-KDD"
CIC_DIR     = DATA_ROOT / "CIC-IDS2017"
UQ_DIR      = DATA_ROOT / "N-UQ-UIDS"

# 输出路径
OUT_PATH = Path(__file__).parent / "calibration.json"


# ---------------------------------------------------------------------------
# 各数据集校准函数
# ---------------------------------------------------------------------------

def calibrate_nsl_kdd() -> dict:
    """NSL-KDD：攻击类别分布（CSV 格式，无列头）。"""
    train_path = NSL_KDD_DIR / "KDDTrain+.txt"
    test_path  = NSL_KDD_DIR / "KDDTest+.txt"

    if not train_path.exists():
        print(f"[WARN] NSL-KDD 不存在，跳过: {train_path}")
        return {}

    print(f"[校准] 加载 NSL-KDD (train + test) ...")
    train = pd.read_csv(train_path, header=None)
    test  = pd.read_csv(test_path,  header=None)
    df    = pd.concat([train, test], ignore_index=True)

    # 第 41 列（索引 41）为攻击标签
    label_col = df.iloc[:, 41].value_counts()
    total        = int(label_col.sum())
    benign_count = int(label_col.get("normal", 0))
    attack_count = total - benign_count

    print(f"  总记录: {total:,} | 正常: {benign_count:,} ({benign_count/total*100:.1f}%) "
          f"| 攻击: {attack_count:,} ({attack_count/total*100:.1f}%)")
    print(f"  攻击类别数: {len(label_col)}")
    print(f"  类别分布: {dict(label_col.head(8))} ...")

    return {
        "dataset":        "NSL-KDD",
        "total_records":  total,
        "benign_ratio":   benign_count / total,
        "attack_ratio":   attack_count / total,
        "detection_prob_estimate": attack_count / total,
        "attack_distribution": {k: float(v / total) for k, v in label_col.to_dict().items()},
        "attack_categories": list(label_col.index),
    }


def calibrate_cic_ids2017() -> dict:
    """CIC-IDS2017：攻击类别分布（Parquet 格式）。"""
    if not CIC_DIR.exists():
        print(f"[WARN] CIC-IDS2017 不存在，跳过: {CIC_DIR}")
        return {}

    pq_files = sorted(CIC_DIR.glob("*.parquet"))
    if not pq_files:
        print(f"[WARN] CIC-IDS2017 Parquet 文件不存在，跳过")
        return {}

    print(f"[校准] 加载 CIC-IDS2017 ({len(pq_files)} 个 parquet) ...")
    dfs = []
    for pfile in pq_files:
        df_part = pd.read_parquet(pfile)
        dfs.append(df_part)
    combined = pd.concat(dfs, ignore_index=True)

    # Parquet 通常有 "Label" 列（大小写敏感）
    label_col = combined["Label"].value_counts()
    total        = int(len(combined))
    benign_count = int(label_col.get("Benign", 0))
    attack_count = total - benign_count

    print(f"  总记录: {total:,} | 正常: {benign_count:,} ({benign_count/total*100:.1f}%) "
          f"| 攻击: {attack_count:,} ({attack_count/total*100:.1f}%)")
    print(f"  攻击类别数: {len(label_col)}")
    safe_labels = [str(x).encode('ascii', 'replace').decode('ascii') for x in label_col.index]
    print(f"  类别: {safe_labels}")

    return {
        "dataset":        "CIC-IDS2017",
        "total_records":  total,
        "benign_ratio":   benign_count / total,
        "attack_ratio":   attack_count / total,
        "detection_prob_estimate": attack_count / total,
        "attack_distribution": {k: float(v / total) for k, v in label_col.to_dict().items()},
        "attack_categories": list(label_col.index),
        "file_count":     len(pq_files),
    }


def calibrate_uq_nids() -> dict:
    """NF-UQ-NIDS：攻击类别分布（CSV 格式，分块读取）。"""
    csv_path = UQ_DIR / "NF-UQ-NIDS-v2.csv"

    if not csv_path.exists():
        print(f"[WARN] NF-UQ-NIDS 不存在，跳过: {csv_path}")
        return {}

    print("[校准] 加载 NF-UQ-NIDS (分块读取) ...")
    label_counts: dict = {}
    total = 0

    # 分块读取，仅取 Label 列，避免内存溢出
    for chunk in pd.read_csv(csv_path, chunksize=500_000, usecols=["Label"]):
        for label, cnt in chunk["Label"].value_counts().to_dict().items():
            label_counts[label] = label_counts.get(label, 0) + cnt
        total += len(chunk)
        print(f"  已处理 {total:,} 行 ...")

    benign_count = int(label_counts.get("Benign", 0))
    attack_count = total - benign_count

    print(f"  总记录: {total:,} | 正常: {benign_count:,} ({benign_count/total*100:.1f}%) "
          f"| 攻击: {attack_count:,} ({attack_count/total*100:.1f}%)")
    print(f"  攻击类别数: {len(label_counts)}")

    return {
        "dataset":        "NF-UQ-NIDS",
        "total_records":  total,
        "benign_ratio":   benign_count / total,
        "attack_ratio":   attack_count / total,
        "detection_prob_estimate": attack_count / total,
        "attack_distribution": {k: float(v / total) for k, v in label_counts.items()},
        "num_attack_categories": len(label_counts),
    }


# ---------------------------------------------------------------------------
# 融合策略
# ---------------------------------------------------------------------------

def fuse_calibration(results: dict) -> dict:
    """融合三个数据集的校准结果，生成统一配置。

    策略：
    - detection_prob：取 CIC-IDS2017（主数据集）的值
    - attack_distribution：取 CIC-IDS2017 的分布
    - 若 CIC-IDS2017 不可用，依次回退到 NSL-KDD → UQ-NIDS
    """
    primary = None
    for name in ["cic_ids2017", "nsl_kdd", "uq_nids"]:
        if results.get(name):
            primary = results[name]
            break

    if primary is None:
        print("[ERROR] 所有数据集均不可用，使用默认参数。")
        return {"detection_prob": 0.23, "primary_attack_distribution": {}, "all_datasets": {}}

    detection_prob = primary["detection_prob_estimate"]
    attack_dist    = primary["attack_distribution"]

    # 检测概率截断在合理范围（避免过高/过低影响博弈）
    detection_prob = max(0.05, min(0.95, detection_prob))

    fused = {
        "detection_prob":                  float(detection_prob),
        "primary_attack_distribution":     attack_dist,
        "primary_dataset":                 primary["dataset"],
        "all_datasets":                   results,
    }

    return fused


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------

def main() -> None:
    print("=" * 60)
    print("博弈环境数据校准")
    print("=" * 60)

    results: dict = {}

    r = calibrate_nsl_kdd()
    if r:
        results["nsl_kdd"] = r

    r = calibrate_cic_ids2017()
    if r:
        results["cic_ids2017"] = r

    r = calibrate_uq_nids()
    if r:
        results["uq_nids"] = r

    fused = fuse_calibration(results)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(fused, f, indent=2, ensure_ascii=False)

    print("=" * 60)
    print(f"校准完成，结果已保存: {OUT_PATH}")
    print("=" * 60)
    print(f"  detection_prob: {fused['detection_prob']:.4f}")
    print(f"  主数据集: {fused.get('primary_dataset', 'N/A')}")
    print(f"  攻击类别数: {len(fused.get('primary_attack_distribution', {}))}")
    print(json.dumps(fused, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
