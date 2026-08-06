---
name: nf-cse-cic-ids2018-v2
description: NF-CSE-CIC-IDS2018-v2 NetFlow dataset - cross-dataset generalization testing
metadata:
  type: project
---

# NF-CSE-CIC-IDS2018-v2 数据集卡片

## 基本信息

- **数据集名称**: NF-CSE-CIC-IDS2018-v2
- **版本**: v2 (NetFlow 特征版本)
- **来源**: UQ Cyber Research Centre
- **下载日期**: 2026-07-29
- **文件路径**: `data/nf-cse-cic-ids2018-v2/`

## 数据描述

基于 CIC-IDS2018 的 NetFlow 特征数据集，经过 UQ Cyber Research Centre 的标准化处理，提供统一的 NetFlow 特征格式。主要用于跨数据集泛化能力评估。

### 文件组成
- `NF-CSE-CIC-IDS2018-v2.csv`: CSV 格式数据
- `NF-CSE-CIC-IDS2018-v2.parquet`: Parquet 格式数据 (推荐)

### 数据特征
- **记录数量**: ~8.5M NetFlow 记录
- **特征数量**: 54 标准化 NetFlow 特征
- **时间跨度**: 多日网络流量
- **攻击类型**: 与 CIC-IDS2017 攻击类型对应

## NetFlow 特征标准

### 核心特征类别
1. **基本流特征**: 源/目的 IP、端口、协议
2. **流量统计**: 包计数、字节计数、持续时间
3. **时间特征**: 流开始时间、结束时间
4. **方向特征**: 上游/下游流量比例
5. **协议特征**: TCP、UDP、ICMP 统计

### 特征一致性
与 CIC-IDS2017 的特征映射关系已建立，支持跨数据集的模型测试。

## 文件校验

| 文件 | SHA256 | 大小 | 记录数 |
|------|--------|------|--------|
| NF-CSE-CIC-IDS2018-v2.csv | [见 .sha256 文件] | ~12GB | ~8.5M |
| NF-CSE-CIC-IDS2018-v2.parquet | [见 .sha256 文件] | ~8GB | ~8.5M |

## 使用建议

### 主要用途
- 跨数据集泛化测试
- 特征标准化验证
- NetFlow 特征性能评估
- 算法鲁棒性测试

### 实验策略
1. **Parquet 优先**: 使用 Parquet 格式以获得更好的读取性能
2. **分批处理**: 大文件分批处理，避免内存压力
3. **特征映射**: 建立与 CIC-IDS2017 的特征对应关系
4. **对比分析**: 与源数据集进行性能对比

## 数据标准化

### UQ NetFlow 标准
- **时间精度**: 1 秒级别
- **IP 处理**: 匿名化保护隐私
- **特征命名**: 统一的 NetFlow 特征命名标准
- **质量保证**: 完整的数据清洗和验证流程

## 预处理建议

1. **格式选择**: 优先使用 Parquet 格式
2. **内存管理**: 分块读取大型文件
3. **特征对齐**: 确保 NetFlow 特征与训练数据集特征一致
4. **性能优化**: 利用其高效的列式存储特性

## 跨数据集映射

### 与 CIC-IDS2017 的映射关系
```python
# 特征映射示例
cic_ids_feature_map = {
    'Flow Duration': 'Flow Duration',
    'Total Fwd Packets': 'Forward Packets',
    'Total Bwd Packets': 'Backward Packets',
    # ... 完整映射见 `data/feature_mappings/`
}
```

## 相关引用

```bibtex
@article{uq_netflow2020,
  title={Machine Learning Based NIDS Datasets},
  author={UQ Cyber Research Centre},
  institution={University of Queensland},
  year={2020}
}
```

## 数据质量

- **完整度**: 高 (>95%)
- **一致性**: 高 (行业标准格式)
- **标准化**: 高 (统一 NetFlow 特征)
- **隐私保护**: 高 (IP 匿名化)

**为什么使用此数据集**: NF-CSE-CIC-IDS2018-v2 提供了标准化的 NetFlow 特征，是测试 AI-MCTS 算法在统一特征格式下跨数据集泛化能力的理想数据集。

**如何应用**: 在 AI-MCTS 项目中，用于验证算法在不同于 CIC-IDS2017 的数据分布下的泛化性能，评估 MCTS 决策策略的鲁棒性，以及特征标准化对检测效果的影响。