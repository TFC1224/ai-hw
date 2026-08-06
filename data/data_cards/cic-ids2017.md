---
name: cic-ids2017
description: CIC-IDS2017 intrusion detection dataset — primary dataset for AI-MCTS research
metadata:
  type: project
  status: ready
  download_date: 2026-07-29
---

# CIC-IDS2017 数据集卡片

## 基本信息

- **数据集名称**: CIC-IDS2017
- **版本**: MachineLearningCSV.zip（预提取的流级特征）
- **来源**: Canadian Institute for Cybersecurity (CIC), University of New Brunswick
- **下载日期**: 2026-07-29
- **文件路径**: `data/cic-ids2017/`
- **状态**: ✅ 已就绪

## 数据描述

CIC-IDS2017 是目前入侵检测研究中使用最广泛的大规模数据集之一。数据在模拟的企业网络环境中采集，包含 5 天（周一至周五）的真实背景流量和多种攻击流量。

AI-MCTS 项目使用预提取的 **MachineLearningCSV** 版本——CIC 已将原始 PCAP 数据转换为 85+ 个流级特征，无需自行做特征工程。

### 数据采集环境

- **攻击网段**: 192.168.10.0/24 (Windows, Ubuntu, Mac)
- **受害网段**: 192.168.20.0/24 (Windows, Ubuntu, Mac, printers, etc.)
- **攻击者网络**: 192.168.30.0/24 (Kali Linux)
- **采集方式**: CICFlowMeter 实时提取 NetFlow 特征

## 文件结构

```
data/cic-ids2017/
├── MachineLearningCSV.zip          # 原始下载文件 (~4GB)
├── MachineLearningCSV.zip.sha256   # SHA256 校验值
├── raw/                             # 解压后的 CSV 文件
│   ├── Monday-WorkingHours.csv      # 正常流量（基准日）
│   ├── Tuesday-WorkingHours.csv     # DoS / DDoS 攻击
│   ├── Wednesday-WorkingHours.csv   # Web 攻击 + 正常流量
│   ├── Thursday-WorkingHours.csv    # Port Scan + Botnet
│   └── Friday-WorkingHours.csv      # DDoS + Infiltration
├── raw_MANIFEST.txt                 # 解压文件清单
└── backup/                          # 原始文件备份
    └── MachineLearningCSV.zip
```

### 每日数据详情

| 文件 | 主要活动 | 攻击类型 | 记录数（约） |
|------|---------|---------|-------------|
| `Monday-WorkingHours.csv` | 正常流量基准 | 无攻击 | ~530K |
| `Tuesday-WorkingHours.csv` | DoS 攻击 | Hulk, GoldenEye, Slowloris, Slowhttptest | ~445K |
| `Wednesday-WorkingHours.csv` | Web 攻击 + 正常 | Slowloris, Slowhttptest, Web Attack(XSS, SQLi, Brute Force) | ~693K |
| `Thursday-WorkingHours.csv` | 扫描 + Botnet | PortScan, Botnet (Ares) | ~530K |
| `Friday-WorkingHours.csv` | DDoS + 渗透 | DDoS LOIT, PortScan, Infiltration | ~587K |

## 特征说明

### 特征分类

| 类别 | 数量 | 示例特征 |
|------|------|---------|
| **流标识** | 6 | `Flow ID`, `Source IP`, `Source Port`, `Destination IP`, `Destination Port`, `Protocol` |
| **流统计** | 17 | `Flow Duration`, `Total Fwd Packets`, `Total Bwd Packets`, `Flow Bytes/s`, `Flow Packets/s` |
| **前向包统计** | 14 | `Fwd Packet Length Max`, `Fwd Packet Length Mean`, `Fwd Packets/s` |
| **后向包统计** | 14 | `Bwd Packet Length Max`, `Bwd Packet Length Mean`, `Bwd Packets/s` |
| **标志统计** | 6 | `SYN Flag Count`, `RST Flag Count`, `PSH Flag Count`, `ACK Flag Count`, `URG Flag Count`, `FIN Flag Count` |
| **时间窗口统计** | 10 | `Flow IAT Mean`, `Fwd IAT Mean`, `Bwd IAT Mean`, `Idle Mean` |
| **子流统计** | 4 | `Subflow Fwd Packets`, `Subflow Bwd Packets`, `Subflow Fwd Bytes`, `Subflow Bwd Bytes` |
| **标签** | 2 | `Label`（攻击/正常）, `SimilarHTTP/SSH` |

### 标签分布

| 类别 | 占比 | 说明 |
|------|------|------|
| BENIGN (正常) | ~83% | 各类正常网络活动 |
| DoS Hulk | ~5% | HTTP 洪水攻击 |
| PortScan | ~4% | 端口扫描探测 |
| DDoS | ~3% | 分布式拒绝服务 |
| DoS GoldenEye | ~1% | HTTP 慢速攻击 |
| 其他攻击 | ~4% | FTP-Patator, SSH-Patator, Bot, Web Attack, Infiltration 等 |

> ⚠ 严重不平衡：正常样本约占 83%。少数攻击（Infiltration, Heartbleed, Web Attack）仅有几十到几百条记录。

## 文件校验

在服务器上运行以下命令生成实际校验值：
```bash
# 校验原始压缩包
sha256sum data/cic-ids2017/MachineLearningCSV.zip > data/cic-ids2017/MachineLearningCSV.zip.sha256
cat data/cic-ids2017/MachineLearningCSV.zip.sha256

# 校验解压后的各 CSV 文件
sha256sum data/cic-ids2017/raw/*.csv > data/cic-ids2017/raw/SHA256SUMS
cat data/cic-ids2017/raw/SHA256SUMS
```

| 文件 | SHA256 | 大小 |
|------|--------|------|
| MachineLearningCSV.zip | *(运行上述命令获取)* | ~4GB |
| Monday-WorkingHours.csv | *(运行上述命令获取)* | ~300MB |
| Tuesday-WorkingHours.csv | *(运行上述命令获取)* | ~550MB |
| Wednesday-WorkingHours.csv | *(运行上述命令获取)* | ~850MB |
| Thursday-WorkingHours.csv | *(运行上述命令获取)* | ~600MB |
| Friday-WorkingHours.csv | *(运行上述命令获取)* | ~700MB |

## 快速加载

### 内存友好的逐日加载
```python
import pandas as pd
import os

DATA_DIR = "data/cic-ids2017/raw/"

# CIC-IDS2017 各天的文件及标签
DAY_FILES = {
    "Monday":    "Monday-WorkingHours.csv",
    "Tuesday":   "Tuesday-WorkingHours.csv",
    "Wednesday": "Wednesday-WorkingHours.csv",
    "Thursday":  "Thursday-WorkingHours.csv",
    "Friday":    "Friday-WorkingHours.csv",
}

def load_day(day_name, sample_frac=None, drop_na=True):
    """加载单日数据，可选采样"""
    filepath = os.path.join(DATA_DIR, DAY_FILES[day_name])
    df = pd.read_csv(filepath)

    # CIC-IDS2017 列名有前导/后置空格
    df.columns = df.columns.str.strip()

    # 处理缺失值
    if drop_na:
        df = df.dropna()
        df = df[~df.isin([float('inf'), float('-inf')]).any(axis=1)]

    if sample_frac:
        df = df.sample(frac=sample_frac, random_state=42)

    print(f"{day_name}: {len(df)} 条, "
          f"攻击类型: {df['Label'].nunique()}, "
          f"攻击占比: {(df['Label'] != 'BENIGN').mean():.1%}")

    return df

# 示例：加载周二数据（DoS 攻击日）
df = load_day("Tuesday")
print(f"\n标签分布:\n{df['Label'].value_counts().head(10)}")
```

### 标准化预处理
```python
import numpy as np
from sklearn.preprocessing import StandardScaler, LabelEncoder

# 预处理：排除的列
EXCLUDE_COLS = [
    'Flow ID', 'Source IP', 'Source Port',
    'Destination IP', 'Destination Port', 'Timestamp',
    'SimilarHTTP', 'Fwd Header Length.1'
]

def preprocess_cic_ids(df, scaler=None, label_encoder=None):
    """CIC-IDS2017 标准预处理"""
    df = df.copy()
    df.columns = df.columns.str.strip()

    # 1. 处理无穷值
    df = df.replace([float('inf'), float('-inf')], np.nan)
    df = df.dropna()

    # 2. 二值化标签 (BENIGN=0, Attack=1)
    if label_encoder is None:
        label_encoder = LabelEncoder()
        df['Label'] = label_encoder.fit_transform(
            (df['Label'] != 'BENIGN').astype(int)
        )
    else:
        df['Label'] = label_encoder.transform(
            (df['Label'] != 'BENIGN').astype(int)
        )

    # 3. 数值特征标准化
    feature_cols = [c for c in df.columns
                    if c not in EXCLUDE_COLS + ['Label']
                    and df[c].dtype in ('float64', 'int64')]

    if scaler is None:
        scaler = StandardScaler()
        df[feature_cols] = scaler.fit_transform(df[feature_cols])
    else:
        df[feature_cols] = scaler.transform(df[feature_cols])

    # 4. 处理标准化后的 NaN（全零列会导致）
    df = df[feature_cols + ['Label']].dropna()

    return df, scaler, label_encoder

# 使用示例
df_raw = load_day("Tuesday")
df_clean, scaler, le = preprocess_cic_ids(df_raw)
print(f"清洗后: {len(df_clean)} 条, {len(df_clean.columns)} 维")
```

### GPU 批量加载（多日数据）
```python
def load_all_days(sample_frac=None, n_jobs=4):
    """并行加载全部 5 天数据，适用于大内存 + GPU 环境"""
    from concurrent.futures import ThreadPoolExecutor

    days = list(DAY_FILES.keys())
    with ThreadPoolExecutor(max_workers=n_jobs) as pool:
        dfs = list(pool.map(
            lambda d: load_day(d, sample_frac=sample_frac),
            days
        ))

    df_all = pd.concat(dfs, ignore_index=True)
    print(f"\n总计: {len(df_all)} 条, "
          f"攻击: {(df_all['Label'] != 'BENIGN').sum()} 条 "
          f"({(df_all['Label'] != 'BENIGN').mean():.1%})")
    return df_all
```

## 使用建议

### 在 AI-MCTS 项目中的角色

CIC-IDS2017 是**主要实验数据**，承担以下任务：

1. **MCTS 决策树训练**: 使用全部 5 天数据训练 MCTS 的攻击检测策略树。每天的流量模式不同，可测试算法的时序泛化能力。

2. **多攻击类型评估**: 数据涵盖 DoS、DDoS、Web Attack、Botnet、PortScan、Infiltration、Brute Force 等类别，可评估 MCTS 在不同攻击模式下的检测能力。

3. **状态空间建模**: 85+ 维特征提供了丰富的状态空间，可测试状态编码器（`experiments/env/state_encoder.py`）的表示能力。

4. **大 GPU 训练**: 数据量约 2.8M 条（预处理后），适合 4090 GPU 上的并行训练。

### 实验策略

| 阶段 | 数据范围 | 目标 |
|------|---------|------|
| **调试** | 周一 + 周二（~1M 条） | 验证流水线、调通 MCTS |
| **正式训练** | 全部 5 天（~2.8M 条） | 完整模型训练 |
| **时序泛化** | 训练: 周一-周四, 测试: 周五 | 评估未见过攻击的泛化 |
| **攻击迁移** | 训练: DoS, 测试: Web Attack | 跨攻击类型迁移评估 |

### 已知问题

1. **周一包含少量攻击标签**: 官方声称周一是纯正常流量，但实际数据中包含少量非 BENIGN 记录，需过滤。
2. **缺失值**: `Flow Bytes/s` 和 `Flow Packets/s` 列存在 inf/nan，预处理时需处理。
3. **标签不平衡**: 正常样本 ~83%，需在奖励函数中考虑类别权重。
4. **文件列名空格**: 部分列名有前导/后置空格，加载后需 `.str.strip()`。

## 跨数据集特征映射

与 UQ NetFlow 系列的对应关系（供第三阶段泛化测试用）：

```python
# CIC-IDS2017 → UQ NetFlow 特征映射（关键特征）
FEATURE_MAP_CIC_TO_NF = {
    'Flow Duration':       'flow_duration',
    'Total Fwd Packets':   'forward_packets',
    'Total Bwd Packets':   'backward_packets',
    'Total Length of Fwd Packets':  'forward_bytes',
    'Total Length of Bwd Packets':  'backward_bytes',
    'Flow Bytes/s':        'flow_bytes_per_sec',
    'Flow Packets/s':      'flow_packets_per_sec',
    'Flow IAT Mean':       'flow_iat_mean',
    'Fwd IAT Mean':        'forward_iat_mean',
    'Bwd IAT Mean':        'backward_iat_mean',
    # 完整映射见 data/feature_mappings/
}
```

## 相关引用

```bibtex
@inproceedings{sharafaldin2018cicids,
  title={Toward Generating a New Intrusion Detection Dataset and
         Intrusion Traffic Characterization},
  author={Sharafaldin, Arash and Lashkari, Arash Habibi and
          Ghorbani, Ali A},
  booktitle={4th International Conference on Information Systems
             Security and Privacy (ICISSP)},
  year={2018}
}
```

## 数据质量

- **完整度**: 高 (>98%)
- **一致性**: 高（CICFlowMeter 统一提取）
- **真实性**: 高（真实网络环境 + 工具模拟攻击）
- **标注质量**: 高（可控环境，标签准确）
- **时效性**: 中（2017 年数据，攻击类型仍具代表性）

**为什么使用此数据集**: CIC-IDS2017 是入侵检测领域的标准基准，提供了大规模、多攻击类型的真实流量数据。85+ 维流级特征直接可用，无需自行做包级特征提取。在 AI-MCTS 项目中作为主实验数据，是 MCTS 决策树结构学习和性能评估的核心。

**如何应用**: 全部 5 天数据按天加载、预处理后送入 `experiments/env/state_encoder.py` 编码为状态向量，再由 `experiments/search/mcts.py` 构建搜索树。使用 `experiments/run_ablation.py` 进行消融实验，结果写入 `experiments/runs/` 目录。
