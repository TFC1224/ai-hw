# AI-MCTS 数据集管理指南

> **最后更新**: 2026-07-29

## 数据就绪状态

| 数据集 | 状态 | 用途 | 格式 | 路径 |
|--------|------|------|------|------|
| NSL-KDD | ✅ 就绪 | 基线验证、快速算法测试 | CSV (.txt) | `data/NSL-KDD/` |
| CIC-IDS2017 | ✅ 就绪 | 主实验、GPU 价值网络训练 | Parquet | `data/CIC-IDS2017/` |
| NF-UQ-NIDS (N-UQ-UIDS) | ✅ 就绪 | 跨数据集泛化测试 | CSV | `data/N-UQ-UIDS/` |

> **最后更新**: 2026-07-29

## 目录概览

```
data/
├── README.md                     # 本文件 — 数据管理指南
├── download.md                   # 数据集下载说明（策略、用途）
├── download_list.md              # 详细下载命令与校验流程
├── scripts/                      # 自动化下载与校验脚本
│   ├── download_all.sh           # 全自动下载脚本
│   ├── download_nsl_kdd.sh       # NSL-KDD 下载
│   ├── download_cic_ids.sh       # CIC-IDS2017 下载（需注册 URL）
│   ├── download_uq_netflow.sh    # UQ NetFlow 下载
│   ├── verify_datasets.sh        # 数据集完整性验证
│   └── generate_inventory.py     # 数据清单生成
├── data_cards/                   # 数据集卡片（元数据、特征说明）
│   ├── dataset_card_template.md  # 卡片模板
│   ├── nsl-kdd.md                # NSL-KDD 数据卡片 ✅
│   ├── cic-ids2017.md            # CIC-IDS2017 数据卡片 ✅
│   ├── nf-cse-cic-ids2018-v2.md  # NF-CSE-CIC-IDS2018 数据卡片
│   └── nf-unsw-nb15-v2.md        # NF-UNSW-NB15 数据卡片
├── feature_mappings/             # 跨数据集特征映射表
│   └── README.md
├── nsl-kdd/                      # [数据] NSL-KDD 文件
├── cic-ids2017/                  # [数据] CIC-IDS2017 文件
├── nf-cse-cic-ids2018-v2/        # [待下载]
├── nf-unsw-nb15-v2/              # [待下载]
└── backup/                       # 数据备份
```

**已更新为：**
```
data/
├── ...
├── NSL-KDD/                     # [数据] NSL-KDD（CSV格式，~25MB）
├── CIC-IDS2017/                 # [数据] CIC-IDS2017（Parquet格式，~0.5GB）
├── N-UQ-UIDS/                   # [数据] NF-UQ-NIDS（CSV格式，~3GB）
└── ...
```

## 快速开始

### 当前可用的实验路径

```bash
# ✅ 路径 1：NSL-KDD 快速验证（推荐首次使用）
#   适合：MCTS 算法调试、流水线测试、消融实验
python3 experiments/run_ablation.py --dataset nsl-kdd

# ✅ 路径 2：CIC-IDS2017 主实验
#   适合：完整 MCTS 训练、多攻击类型评估、GPU 性能测试
python3 experiments/run_ablation.py --dataset cic-ids2017

# ✅ 路径 3：NSL-KDD → CIC-IDS2017 迁移
#   适合：验证算法的跨数据集泛化能力
python3 experiments/run_ablation.py --source nsl-kdd --target cic-ids2017
```

### 数据校验

```bash
# 校验当前就绪的数据集
bash data/scripts/verify_datasets.sh

# 生成数据清单（JSON + Markdown）
python3 data/scripts/generate_inventory.py
```

### 获取剩余数据集

```bash
# UQ NetFlow（泛化测试用，需代理或手动下载）
# 国内服务器需先设置代理：
export https_proxy=http://your-proxy:port
bash data/scripts/download_uq_netflow.sh
```

## 数据集使用优先级

### 第一优先级：NSL-KDD ✅（基线验证）
- **用途**: 算法初步验证、流水线测试、调试
- **大小**: ~25 MB
- **加载时间**: <1 秒
- **适用**: 快速原型开发、CI/CD 冒烟测试

### 第二优先级：CIC-IDS2017 ✅（主要研究）
- **用途**: 核心算法训练、大规模评估、多攻击类型检测
- **大小**: ~4 GB (压缩) / ~3 GB (解压)
- **加载时间**: 30-60 秒（全部 5 天）
- **适用**: 主要研究实验、GPU 训练

### 第三优先级：UQ NetFlow ⬇（泛化测试）
- **用途**: 跨数据集泛化、算法鲁棒性
- **大小**: ~15 GB (总计)
- **适用**: 算法泛化评估（可在主实验结束后再准备）

## 实验流程建议

### 当前阶段（数据已就绪）

```
NSL-KDD                  CIC-IDS2017              UQ NetFlow
  ✅                        ✅                         ⬇
  │                         │                          │
  ├─ 1. Smoke Test         │                          │
  │   (MCTS 功能验证)       │                          │
  │                         │                          │
  ├─ 2. Ablation Baseline  │                          │
  │   (消融实验基准)         │                          │
  │                         │                          │
  └─ 3. ── 迁移测试 ───→   ├─ 4. Full Training       │
                            │   (完整 MCTS 训练)        │
                            │                          │
                            ├─ 5. Attack Analysis      │
                            │   (多攻击类型评估)         │
                            │                          │
                            └─ 6. ── 泛化测试 ───→    (待下载)
```

### 推荐实验顺序

1. **Day 1**: NSL-KDD Smoke Test — 确保 MCTS 搜索树、状态编码器、奖励函数正确运行
2. **Day 2-3**: NSL-KDD 完整消融实验 — 建立 baseline 指标
3. **Day 4-10**: CIC-IDS2017 逐日训练 — 先用周一、周二数据调试，再扩展到全部 5 天
4. **Day 11-14**: CIC-IDS2017 时序泛化 + 攻击迁移实验
5. **后续**: 准备 UQ NetFlow 进行跨数据集泛化

## 常见问题解决

### 数据加载
- **CIC-IDS2017 列名空格**: `df.columns = df.columns.str.strip()`
- **inf/nan 值**: `df.replace([float('inf'), float('-inf')], np.nan).dropna()`
- **内存不足**: 使用 `sample_frac` 参数逐日加载，不要一次加载全部

### 存储问题
- **空间不足**: CIC-IDS2017 解压后 ~3GB，50G 磁盘足够
- **备份策略**: 原始 zip 保留在 `backup/` 目录，解压文件可重新生成

### 标签问题
- **攻击类别不统一**: NSL-KDD 和 CIC-IDS2017 的标签体系不同，跨数据集实验时注意映射
- **严重不平衡**: R2L/U2R（NSL-KDD）和 Infiltration（CIC-IDS2017）占比极低，需特殊处理

## 数据管理最佳实践

### 版本控制
- 数据文件不纳入 Git（`.gitignore` 已配置）
- 校验文件（`.sha256`）和数据卡纳入版本控制
- 记录每次实验使用的数据版本

### 质量保证
- 每次运行实验前执行 `verify_datasets.sh`
- 实验日志中记录数据 MD5/SHA256
- 定期检查数据完整性

### 文档维护
- 数据下载/解压后更新数据卡片
- 记录预处理参数到实验日志
- 特征映射变更时更新 `feature_mappings/`

---

**关联文档**:
- 下载策略: [`download.md`](download.md)
- 下载命令: [`download_list.md`](download_list.md)
- 数据卡片: [`data_cards/`](data_cards/)
- 特征映射: [`feature_mappings/`](feature_mappings/)
