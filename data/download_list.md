# 数据集下载清单

> ⚠ **执行路径说明**：本文档中的所有命令默认从**项目根目录**（`ai-MCTS/`）执行。
> 各独立下载脚本位于 `data/scripts/`，也可进入 `data/` 目录后按相对路径调用。
>
> **当前状态**（2026-07-29）：NSL-KDD ✅ | CIC-IDS2017 ✅ | UQ NetFlow ⬇ 待获取

## 主数据集

| 数据集 | 来源 | 优先级别 | 状态 | 建议本地路径 |
|--------|------|----------|------|--------------|
| CIC-IDS2017 (MachineLearningCSV) | https://www.unb.ca/cic/datasets/ids-2017.html | 高 | ✅ 就绪 | `data/cic-ids2017/` |
| NF-CSE-CIC-IDS2018-v2 (UQ NetFlow) | https://www.cyber.uq.edu.au/project/machine-learning-based-nids-datasets | 中 | ⬇ 待获取 | `data/nf-cse-cic-ids2018-v2/` |
| NF-UNSW-NB15-v2 (UQ NetFlow) | https://www.cyber.uq.edu.au/project/machine-learning-based-nids-datasets | 中 | ⬇ 待获取 | `data/nf-unsw-nb15-v2/` |

## 控制/扩展数据

| 数据集 | 来源 | 用途 | 状态 |
|--------|------|------|------|
| NSL-KDD | https://www.unb.ca/cic/datasets/nsl.html | 流水线与小规模实验验证 | ✅ 就绪 |
| UNSW-NB15 | https://research.unsw.edu.au/projects/unsw-nb15-dataset | 跨数据集泛化 | ⬇ 待获取 |
| S-DAPT-2026（可选） | https://arxiv.org/abs/2601.06690 | 多阶段攻击状态建模 | ⬇ 按需 |

## 下载命令（详细）

### 环境准备
```bash
# 创建目录结构（从项目根目录执行）
mkdir -p data/{cic-ids2017,nf-cse-cic-ids2018-v2,nf-unsw-nb15-v2,nsl-kdd,raw,processed,data-cards}
# 设置下载进度跟踪
export DOWNLOAD_LOG="data/download_progress.log"
```

### CIC-IDS2017 主数据集
```bash
# 下载 MachineLearningCSV（推荐的核心数据集）
# 需要从官方页面获取最新链接，通常需要注册
curl -L --progress-bar \
  -o data/cic-ids2017/MachineLearningCSV.zip \
  "https://storage.googleapis.com/cic-ids2017/MLCSV.zip" \
  2>&1 | tee $DOWNLOAD_LOG

# 下载完整的流量记录（可选，体积较大）
curl -L --progress-bar \
  -o data/cic-ids2017/GeneratedLabelledFlows.zip \
  "https://storage.googleapis.com/cic-ids2017/Flows.zip" \
  2>&1 | tee $DOWNLOAD_LOG

# 解压并清理
cd data/cic-ids2017/
unzip MachineLearningCSV.zip -d raw/
unzip GeneratedLabelledFlows.zip -d full_data/
rm *.zip  # 保留原始 zip 文件在备份位置
```

### UQ NetFlow 数据集
```bash
# NF-CSE-CIC-IDS2018-v2 (高优先级)
curl -L --progress-bar \
  -o data/nf-cse-cic-ids2018-v2/NF-CSE-CIC-IDS2018-v2.csv \
  "https://cloudstor.aarnet.edu.au/plus/s/ds5zW91vdgjEj9i/download?path=%2FNF-CSE-CIC-IDS2018-v2&files=NF-CSE-CIC-IDS2018-v2.csv" \
  2>&1 | tee $DOWNLOAD_LOG

# NF-UNSW-NB15-v2 (中优先级)
curl -L --progress-bar \
  -o data/nf-unsw-nb15-v2/NF-UNSW-NB15-v2.csv \
  "https://cloudstor.aarnet.edu.au/plus/s/ds5zW91vdgjEj9i/download?path=%2FNF-UNSW-NB15-v2&files=NF-UNSW-NB15-v2.csv" \
  2>&1 | tee $DOWNLOAD_LOG

# Parquet 格式（如果需要，处理更高效）
curl -L --progress-bar \
  -o data/nf-cse-cic-ids2018-v2/NF-CSE-CIC-IDS2018-v2.parquet \
  "https://cloudstor.aarnet.edu.au/plus/s/ds5zW91vdgjEj9i/download?path=%2FNF-CSE-CIC-IDS2018-v2&files=NF-CSE-CIC-IDS2018-v2.parquet" \
  2>&1 | tee $DOWNLOAD_LOG

curl -L --progress-bar \
  -o data/nf-unsw-nb15-v2/NF-UNSW-NB15-v2.parquet \
  "https://cloudstor.aarnet.edu.au/plus/s/ds5zW91vdgjEj9i/download?path=%2FNF-UNSW-NB15-v2&files=NF-UNSW-NB15-v2.parquet" \
  2>&1 | tee $DOWNLOAD_LOG
```

### NSL-KDD 对照数据集
```bash
# 快速下载验证数据集
curl -L --progress-bar \
  -o data/nsl-kdd/KDDTrain.csv \
  "https://github.com/amrityadav1214/NSL-KDD/raw/master/KDDTrain.csv" \
  2>&1 | tee $DOWNLOAD_LOG

curl -L --progress-bar \
  -o data/nsl-kdd/KDDTest.csv \
  "https://github.com/amrityadav1214/NSL-KDD/raw/master/KDDTest.csv" \
  2>&1 | tee $DOWNLOAD_LOG
```

## 校验流程（完整）

### 基础校验
```bash
# 计算并记录所有文件的 SHA-256
sha256sum data/cic-ids2017/MachineLearningCSV.zip > data/cic-ids2017/MachineLearningCSV.zip.sha256
sha256sum data/nf-cse-cic-ids2018-v2/NF-CSE-CIC-IDS2018-v2.csv > data/nf-cse-cic-ids2018-v2/NF-CSE-CIC-IDS2018-v2.csv.sha256
sha256sum data/nf-cse-cic-ids2018-v2/NF-CSE-CIC-IDS2018-v2.parquet > data/nf-cse-cic-ids2018-v2/NF-CSE-CIC-IDS2018-v2.parquet.sha256
sha256sum data/nf-unsw-nb15-v2/NF-UNSW-NB15-v2.csv > data/nf-unsw-nb15-v2/NF-UNSW-NB15-v2.csv.sha256
sha256sum data/nf-unsw-nb15-v2/NF-UNSW-NB15-v2.parquet > data/nf-unsw-nb15-v2/NF-UNSW-NB15-v2.parquet.sha256
sha256sum data/nsl-kdd/KDDTrain.csv > data/nsl-kdd/KDDTrain.csv.sha256
sha256sum data/nsl-kdd/KDDTest.csv > data/nsl-kdd/KDDTest.csv.sha256

# 生成各目录合并校验文件（仅含数据文件，排除 .sha256 本身）
cat data/nf-cse-cic-ids2018-v2/NF-CSE-CIC-IDS2018-v2.csv.sha256 \
    data/nf-cse-cic-ids2018-v2/NF-CSE-CIC-IDS2018-v2.parquet.sha256 \
    > data/nf-cse-cic-ids2018-v2/SHA256SUMS
cat data/nf-unsw-nb15-v2/NF-UNSW-NB15-v2.csv.sha256 \
    data/nf-unsw-nb15-v2/NF-UNSW-NB15-v2.parquet.sha256 \
    > data/nf-unsw-nb15-v2/SHA256SUMS
cat data/nsl-kdd/KDDTrain.csv.sha256 \
    data/nsl-kdd/KDDTest.csv.sha256 \
    > data/nsl-kdd/SHA256SUMS

# 验证文件完整性
echo "验证 CIC-IDS2017..."
sha256sum -c data/cic-ids2017/MachineLearningCSV.zip.sha256
echo "验证 NF-CSE-CIC-IDS2018..."
sha256sum -c data/nf-cse-cic-ids2018-v2/SHA256SUMS
echo "验证 NF-UNSW-NB15..."
sha256sum -c data/nf-unsw-nb15-v2/SHA256SUMS
echo "验证 NSL-KDD..."
sha256sum -c data/nsl-kdd/SHA256SUMS
```

### 内容校验
```python
# Python 脚本快速验证数据集内容
#!/usr/bin/env python3
import pandas as pd
import sys

def validate_dataset(filepath, expected_min_rows=None):
    try:
        df = pd.read_csv(filepath)
        print(f"✓ {filepath}: {len(df)} 行, {len(df.columns)} 列")
        if expected_min_rows and len(df) < expected_min_rows:
            print(f"⚠ 警告：行数 {len(df)} 少于预期 {expected_min_rows}")
        return True
    except Exception as e:
        print(f"✗ {filepath}: 读取失败 - {e}")
        return False

# 验证各数据集
datasets = [
    ("data/nsl-kdd/KDDTrain.csv", 10000),
    ("data/nsl-kdd/KDDTest.csv", 10000),
    ("data/cic-ids2017/raw/Monday-WorkingHours.csv", 50000),
    ("data/nf-cse-cic-ids2018-v2/NF-CSE-CIC-IDS2018-v2.csv", 100000)
]

success_count = sum(validate_dataset(*dataset) for dataset in datasets)
print(f"\n验证完成: {success_count}/{len(datasets)} 个数据集正常")
```

## 备份策略

### 本地备份
```bash
# 创建备份目录
mkdir -p data/backup/{cic-ids2017,uq-netflow,nsl-kdd}

# 复制原始文件到备份
cp data/cic-ids2017/*.zip data/backup/cic-ids2017/
cp data/nf-cse-cic-ids2018-v2/*.csv data/nf-cse-cic-ids2018-v2/*.parquet data/backup/uq-netflow/
cp data/nf-unsw-nb15-v2/*.csv data/nf-unsw-nb15-v2/*.parquet data/backup/uq-netflow/
cp data/nsl-kdd/*.csv data/backup/nsl-kdd/

# 生成备份清单
ls data/backup/cic-ids2017/ > data/backup/cic-ids2017_MANIFEST.txt
ls data/backup/uq-netflow/ > data/backup/uq-netflow_MANIFEST.txt
ls data/backup/nsl-kdd/ > data/backup/nsl-kdd_MANIFEST.txt
```

### 云存储备份（推荐）
```bash
# 上传到云存储（示例使用 rsync 到云服务器）
rsync -av --progress data/backup/ user@cloud-server:/backup/ai-MCTS-data-backup/

# 或使用云存储 CLI（如 AWS S3）
aws s3 sync data/backup/ s3://my-bucket/ai-mcts-data/ --progress
```

## 数据集使用优先级

### 第一阶段：快速验证（1-2 天）
- 使用 NSL-KDD 测试基础算法
- 验证数据加载和预处理流程
- 检查 GPU/资源分配配置

### 第二阶段：主实验（2-4 周）
- 采用 CIC-IDS2017 进行核心研究
- 完整的 MCTS 算法训练和评估
- 跨多种攻击类型的性能分析

### 第三阶段：泛化测试（1-2 周）
- 使用 UQ NetFlow 测试跨数据集泛化
- 验证算法在不同特征分布下的表现
- 综合性能报告和对比分析

## 下载脚本自动化

### 完整下载脚本 (`download_all.sh`)
> 以下为手动版脚本骨架。完整的可执行自动化脚本见 `data/scripts/download_all.sh`，
> 从项目根目录执行：`bash data/scripts/download_all.sh`。

```bash
#!/bin/bash
# 全自动下载脚本（从项目根目录执行）
set -e

echo "开始下载 AI-MCTS 数据集..."
date > data/download_progress.log

# 创建目录
mkdir -p data/{cic-ids2017,nf-cse-cic-ids2018-v2,nf-unsw-nb15-v2,nsl-kdd,raw,processed,data-cards}

# 分阶段下载
echo "阶段 1: 下载 NSL-KDD（基线数据集）..."
bash data/scripts/download_nsl_kdd.sh

echo "阶段 2: 下载 CIC-IDS2017（主数据集）..."
bash data/scripts/download_cic_ids.sh

echo "阶段 3: 下载 UQ NetFlow（泛化测试）..."
bash data/scripts/download_uq_netflow.sh

echo "执行完整性校验..."
bash data/scripts/verify_datasets.sh

echo "生成数据清单..."
python3 data/scripts/generate_inventory.py

date >> data/download_progress.log
echo "下载完成！进度记录在 data/download_progress.log"
```

## 常见问题处理

### 网络问题
```bash
# 设置下载重试机制
curl -L --retry 3 --retry-delay 5 --progress-bar -o output.zip "download_url"

# 使用代理服务器（如果需要）
export https_proxy=http://proxy.company.com:8080
curl -L --progress-bar -o output.zip "download_url"
```

### 存储空间问题
```bash
# 检查可用空间
df -h data/

# 分块下载大文件
curl -L --range 0-999999999 -o part1.bin "download_url"
curl -L --range 1000000000- -o part2.bin "download_url"
cat part1.bin part2.bin > complete_file
```

### 权限问题
```bash
# 修复目录权限
chmod 755 data/
chmod 644 data/cic-ids2017/*.csv
chmod 644 data/nf-cse-cic-ids2018-v2/*.csv
```

## 数据卡与元数据

下载后请在 `data/data_cards/` 下按模板填写数据卡，模板见
`data/data_cards/dataset_card_template.md`。每个数据集的详细元数据
记录将有助于后续的实验管理和结果复现。

已填好的数据卡：
- [`data/data_cards/nsl-kdd.md`](data_cards/nsl-kdd.md)
- [`data/data_cards/cic-ids2017.md`](data_cards/cic-ids2017.md)
- [`data/data_cards/nf-cse-cic-ids2018-v2.md`](data_cards/nf-cse-cic-ids2018-v2.md)
- [`data/data_cards/nf-unsw-nb15-v2.md`](data_cards/nf-unsw-nb15-v2.md)

---

**关联文档**：本文档为 `data/download.md` 的详细命令配套。下载策略与用途请先阅读 `data/download.md`。
