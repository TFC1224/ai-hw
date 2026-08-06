# NF-UQ-NIDS 数据卡片

> **数据集名称**: NF-UQ-NIDS（统一 NetFlow 格式网络入侵检测数据集）
> **版本**: v2
> **来源**: University of Queensland Cyber Research Centre
> **获取日期**: 2026-07-29
> **状态**: ✅ 就绪

## 基本信息

| 属性 | 值 |
|------|-----|
| 总记录数 | 11,994,893 |
| 文件格式 | CSV |
| 文件大小 | ~3 GB |
| 良性流量 | 9,208,048 (76.77%) |
| 攻击流量 | 2,786,845 (23.23%) |

## 攻击类别

| 类别 | 记录数 | 占比 |
|------|--------|------|
| Benign | 9,208,048 | 76.77% |
| DoS | (合并子类别) | |
| DDoS | (合并子类别) | |
| Brute-Force | (合并子类别) | |
| Injection | (合并子类别) | |
| 其他 | | |

> 注：UQ 将多个子攻击类别合并为父类别（如 Hulk/SlowHTTP/Slowloris → DoS）

## 特征

统一 NetFlow 格式，字段与 CIC-IDS2017 兼容，便于跨数据集泛化实验。

## 用途

- 跨数据集泛化评估
- 验证算法在不同网络拓扑下的鲁棒性
- 验证 MCTS 策略的迁移能力

## 引用

```
"NF-UQ-NIDS: A Comprehensive Network Intrusion Detection Dataset"
University of Queensland Cyber Research Centre
https://staff.itee.uq.edu.au/marius/NIDS_datasets/
```
