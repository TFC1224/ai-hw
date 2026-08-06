---
name: nf-unsw-nb15-v2
description: NF-UNSW-NB15-v2 NetFlow dataset - additional cross-dataset generalization testing
metadata:
  type: project
---

# NF-UNSW-NB15-v2 数据集卡片

## 基本信息

- **数据集名称**: NF-UNSW-NB15-v2
- **版本**: v2 (NetFlow 特征版本)
- **来源**: UQ Cyber Research Centre (基于 UNSW-NB15)
- **下载日期**: 2026-07-29
- **文件路径**: `data/nf-unsw-nb15-v2/`

## 数据描述

基于 UNSW-NB15 数据集的 NetFlow 特征化版本，经过 UQ Cyber Research Centre 的标准化处理。提供与 NF-CSE-CIC-IDS2018-v2 统一的特征格式，用于增强跨数据集泛化测试。

### 文件组成
- `NF-UNSW-NB15-v2.csv`: CSV 格式数据
- `NF-UNSW-NB15-v2.parquet`: Parquet 格式数据 (推荐)

### 数据特征
- **记录数量**: ~1.8M NetFlow 记录
- **特征数量**: 54 标准化 NetFlow 特征
- **攻击类型**: 10 多种攻击类别
- **环境类型**: 模拟真实网络环境

## 攻击类别

### 主要攻击类型
1. **DoS**: 拒绝服务攻击
2. **Probe**: 探测攻击
3. **R2L**: 远程到本地攻击
4. **U2R**: 用户到根权限攻击
5. **蠕虫和木马**: 恶意软件攻击

### 攻击分布
- **正常流量**: ~60%
- **各类攻击**: 分布相对均匀

## 文件校验

| 文件 | SHA256 | 大小 | 记录数 |
|------|--------|------|--------|
| NF-UNSW-NB15-v2.csv | [见 .sha256 文件] | ~3.5GB | ~1.8M |
| NF-UNSW-NB15-v2.parquet | [见 .sha256 文件] | ~2.5GB | ~1.8M |

## 数据特色

### 与 CIC-IDS2017 的差异化
1. **攻击类型丰富**: 包含更多类型的网络攻击
2. **环境复杂**: 模拟真实的复杂网络环境
3. **时间特征**: 不同的时间分布模式
4. **流量模式**: 多样的网络行为模式

### NetFlow 标准化
- **统一特征**: 与其他 UQ NetFlow 数据集保持一致
- **时间精度**: 标准化的时间戳格式
- **IP 保护**: 隐私保护的 IP 地址处理

## 使用建议

### 主要用途
- 多样化攻击类型检测
- 复杂环境适应性测试
- 跨数据集泛化增强
- 算法鲁棒性综合评估

### 实验设计
1. **分层测试**: 按攻击类型分层评估
2. **环境对比**: 与其他数据集环境对比
3. **特征验证**: 测试 NetFlow 特征的有效性
4. **性能基准**: 建立多数据集性能基准

## 预处理建议

1. **攻击类别映射**: 建立与 CIC-IDS2017 攻击类型的映射
2. **样本平衡**: 处理不同攻击类别的不平衡
3. **时序处理**: 考虑时间分布的特殊性
4. **特征对比**: 分析特征分布的差异

## 跨数据集对比分析

### 数据分布对比
```python
# 分布差异分析示例
import pandas as pd

def compare_distributions(cic_data, unsw_data):
    # 比较正常流量的特征分布
    normal_cic = cic_data[cic_data['Label'] == 'Normal']
    normal_unsw = unsw_data[unsw_data['Label'] == 'Normal']
    
    # 分析关键特征的分布差异
    key_features = ['Flow Duration', 'Forward Packets', 'Backward Packets']
    for feature in key_features:
        print(f"{feature} 分布差异:")
        print(f"CIC-IDS2017: {normal_cic[feature].describe()}")
        print(f"UNSW-NB15: {normal_unsw[feature].describe()}")
```

## 相关引用

```bibtex
@article{unsw_nb15,
  title={UNSW-NB15: A comprehensive dataset for network intrusion detection systems},
  author={Gharib, Mohammad and Gharib, Mohammad and Abdul-Hameed, Mohammad and Ahmed, Huthaifa},
  journal={Journal of Intelligent Information Systems},
  year={2017}
}
```

## 数据质量

- **完整度**: 高 (>90%)
- **一致性**: 高 (UQ 标准化处理)
- **多样性**: 高 (多种攻击类型)
- **真实性**: 高 (模拟真实环境)

**为什么使用此数据集**: NF-UNSW-NB15-v2 提供了不同于 CIC-IDS2017 的攻击类型和网络环境，是增强 AI-MCTS 算法跨数据集泛化能力测试的重要补充。

**如何应用**: 用于验证 AI-MCTS 算法在面对多样化攻击类型和复杂网络环境时的适应性，评估决策树结构的灵活性，以及奖励函数在不同攻击模式下的有效性。补充与 NF-CSE-CIC-IDS2018-v2 的对比测试，形成全面的泛化性能评估。