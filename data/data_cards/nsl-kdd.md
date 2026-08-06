---
name: nsl-kdd
description: NSL-KDD intrusion detection dataset — baseline for algorithm validation
metadata:
  type: project
  status: ready
  download_date: 2026-07-29
---

# NSL-KDD 数据集卡片

## 基本信息

- **数据集名称**: NSL-KDD
- **版本**: KDD Cup 1999 改进版
- **来源**: University of New Brunswick (UNB) Cyber Security
- **下载日期**: 2026-07-29
- **文件路径**: `data/nsl-kdd/`
- **状态**: ✅ 已就绪

## 数据描述

NSL-KDD 是对原始 KDD Cup 1999 数据集的改进版本，移除了重复记录并修正了错误标注。每条记录代表一个网络连接，包含 41 个特征和 1 个标签。

本数据集在 AI-MCTS 项目中用于**快速算法验证**和**流水线功能测试**。

### 文件组成

| 文件 | 大小 | 行数 | 说明 |
|------|------|------|------|
| `KDDTrain.csv` | ~18-20 MB | 125,973 | 训练集（含标签） |
| `KDDTest.csv` | ~7-9 MB | 22,544 | 测试集（含标签） |

### 标签分布

| 类别 | 类型 | 训练集占比 | 说明 |
|------|------|-----------|------|
| Normal | 正常 | ~53% | 正常网络流量 |
| DoS | 拒绝服务 | ~37% | 如 SYN Flood、smurf |
| Probe | 探测 | ~9% | 如 port scan、nmap |
| R2L | 远程到本地 | ~1% | 如 password guessing |
| U2R | 用户到根 | ~0.04% | 如 buffer overflow |

> ⚠ R2L 和 U2R 类别严重不平衡，训练时需要考虑类别权重或重采样。

## 41 个特征说明

### 基础 TCP 特征 (9 个)
`duration`, `protocol_type`, `service`, `flag`, `src_bytes`, `dst_bytes`, `land`, `wrong_fragment`, `urgent`

### 内容特征 (13 个)
`hot`, `num_failed_logins`, `logged_in`, `num_compromised`, `root_shell`, `su_attempted`, `num_root`, `num_file_creations`, `num_shells`, `num_access_files`, `num_outbound_cmds`, `is_host_login`, `is_guest_login`

### 流量统计特征 (19 个) — 基于 2 秒时间窗口
`count`, `srv_count`, `serror_rate`, `srv_serror_rate`, `rerror_rate`, `srv_rerror_rate`, `same_srv_rate`, `diff_srv_rate`, `srv_diff_host_rate`, `dst_host_count`, `dst_host_srv_count`, `dst_host_same_srv_rate`, `dst_host_diff_srv_rate`, `dst_host_same_src_port_rate`, `dst_host_srv_diff_host_rate`, `dst_host_serror_rate`, `dst_host_srv_serror_rate`, `dst_host_rerror_rate`, `dst_host_srv_rerror_rate`

## 文件校验

在服务器上运行以下命令生成实际校验值：
```bash
sha256sum data/nsl-kdd/KDDTrain.csv > data/nsl-kdd/KDDTrain.csv.sha256
sha256sum data/nsl-kdd/KDDTest.csv > data/nsl-kdd/KDDTest.csv.sha256
cat data/nsl-kdd/*.sha256
```

| 文件 | SHA256 | 大小 | 行数 |
|------|--------|------|------|
| KDDTrain.csv | *(运行上述命令获取)* | ~18-20 MB | 125,973 |
| KDDTest.csv | *(运行上述命令获取)* | ~7-9 MB | 22,544 |

## 快速加载

### Python 加载代码
```python
import pandas as pd

# NSL-KDD 列名
COLUMNS = [
    "duration", "protocol_type", "service", "flag", "src_bytes",
    "dst_bytes", "land", "wrong_fragment", "urgent", "hot",
    "num_failed_logins", "logged_in", "num_compromised", "root_shell",
    "su_attempted", "num_root", "num_file_creations", "num_shells",
    "num_access_files", "num_outbound_cmds", "is_host_login",
    "is_guest_login", "count", "srv_count", "serror_rate",
    "srv_serror_rate", "rerror_rate", "srv_rerror_rate",
    "same_srv_rate", "diff_srv_rate", "srv_diff_host_rate",
    "dst_host_count", "dst_host_srv_count", "dst_host_same_srv_rate",
    "dst_host_diff_srv_rate", "dst_host_same_src_port_rate",
    "dst_host_srv_diff_host_rate", "dst_host_serror_rate",
    "dst_host_srv_serror_rate", "dst_host_rerror_rate",
    "dst_host_srv_rerror_rate", "label", "difficulty"
]

# 加载数据
train_df = pd.read_csv("data/nsl-kdd/KDDTrain.csv", header=None, names=COLUMNS)
test_df = pd.read_csv("data/nsl-kdd/KDDTest.csv", header=None, names=COLUMNS)

# 简化标签（将细粒度攻击类型映射到 5 大类）
ATTACK_CATEGORY = {
    # DoS
    'back': 'DoS', 'land': 'DoS', 'neptune': 'DoS', 'pod': 'DoS',
    'smurf': 'DoS', 'teardrop': 'DoS', 'apache2': 'DoS',
    'udpstorm': 'DoS', 'processtable': 'DoS', 'mailbomb': 'DoS',
    # Probe
    'satan': 'Probe', 'ipsweep': 'Probe', 'nmap': 'Probe',
    'portsweep': 'Probe', 'mscan': 'Probe', 'saint': 'Probe',
    # R2L
    'guess_passwd': 'R2L', 'ftp_write': 'R2L', 'imap': 'R2L',
    'phf': 'R2L', 'multihop': 'R2L', 'warezclient': 'R2L',
    'warezmaster': 'R2L', 'spy': 'R2L', 'snmpgetattack': 'R2L',
    'named': 'R2L', 'snmpguess': 'R2L', 'xlock': 'R2L',
    'xsnoop': 'R2L', 'sendmail': 'R2L',
    # U2R
    'buffer_overflow': 'U2R', 'loadmodule': 'U2R', 'rootkit': 'U2R',
    'perl': 'U2R', 'sqlattack': 'U2R', 'xterm': 'U2R', 'ps': 'U2R',
}
train_df['category'] = train_df['label'].map(ATTACK_CATEGORY).fillna('Normal')
test_df['category'] = test_df['label'].map(ATTACK_CATEGORY).fillna('Normal')

print(f"训练集: {len(train_df)} 条")
print(f"测试集: {len(test_df)} 条")
print(f"\n训练集标签分布:\n{train_df['category'].value_counts()}")
```

### 预处理流水线
```python
from sklearn.preprocessing import StandardScaler, LabelEncoder
import numpy as np

def preprocess_nsl_kdd(df, scaler=None, encoders=None):
    """NSL-KDD 标准预处理"""
    df = df.copy()

    # 1. 数值特征标准化
    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    numeric_cols = [c for c in numeric_cols if c not in ('label', 'difficulty')]

    if scaler is None:
        scaler = StandardScaler()
        df[numeric_cols] = scaler.fit_transform(df[numeric_cols])
    else:
        df[numeric_cols] = scaler.transform(df[numeric_cols])

    # 2. 类别特征编码
    cat_cols = ['protocol_type', 'service', 'flag']
    if encoders is None:
        encoders = {}
        for col in cat_cols:
            encoders[col] = LabelEncoder()
            df[col] = encoders[col].fit_transform(df[col].astype(str))
    else:
        for col in cat_cols:
            df[col] = encoders[col].transform(df[col].astype(str))

    # 3. 提取标签
    if 'category' not in df.columns:
        df['category'] = df['label'].map(ATTACK_CATEGORY).fillna('Normal')

    return df, scaler, encoders
```

## 使用建议

### 适用场景
- MCTS 算法初步验证与调试
- 状态编码器功能测试
- 奖励函数设计验证
- 小规模超参数搜索
- 流水线集成测试

### 不适用场景
- 大规模性能评估（数据集太小）
- 现代攻击检测（数据来自 1999 年）
- 加密流量分析（无加密流量）
- 跨数据集泛化的唯一依据

### 在 AI-MCTS 项目中的实验策略
1. **Smoke Test**: 使用 NSL-KDD 验证 MCTS 树构建、搜索和评估流水线
2. **Ablation Baseline**: 作为消融实验的小规模对照组
3. **Debug Mode**: 单步调试用（数据量小，加载快）

## 相关引用

```bibtex
@article{tavallali2018,
  title={A Detailed Analysis of the NSL-KDD Dataset},
  author={Tavallaee, Mahbod and Bagheri, Ebrahim and Lu, Wei and Ghorbani, Ali A},
  journal={IEEE Symposium on Computational Intelligence for Security and Defense Applications},
  year={2009}
}
```

## 数据质量

- **完整度**: 高 (>95%，训练集无缺失值)
- **一致性**: 高（统一格式，无编码问题）
- **噪声水平**: 低（已移除原始 KDD99 的重复记录）
- **标注质量**: 中等（难度级别标记了部分歧义样本）
- **时效性**: 低（1999 年数据，攻击模式过时）

**为什么使用此数据集**: 小而完整，秒级加载，适合快速验证 MCTS 算法核心逻辑。作为经典基线，结果可与其他文献对比。

**如何应用**: 在 AI-MCTS 项目中作为第一阶段验证数据，测试决策树构建、状态空间编码、奖励函数等核心组件的正确性。通过后再迁移到 CIC-IDS2017 进行主实验。
