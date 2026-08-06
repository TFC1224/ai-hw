# 数据集下载说明

> ⚠ **执行路径说明**：本文档中的所有命令默认从**项目根目录**（`ai-MCTS/`）执行。
> 详细的下载命令、校验步骤和自动化脚本请参阅 [`download_list.md`](download_list.md)。

为避免把大文件提交进 Git，`data/` 目录在 `.gitignore` 中被忽略。
本目录仅保存数据卡、下载脚本与预处理结果。

---

## 当前数据就绪状态

| 数据集 | 状态 | 日期 | 说明 |
|--------|------|------|------|
| NSL-KDD | ✅ 就绪 | 2026-07-29 | 基线验证可用 |
| CIC-IDS2017 | ✅ 就绪 | 2026-07-29 | 主实验可用 |
| NF-CSE-CIC-IDS2018-v2 | ⬇ 待获取 | — | 需代理或手动下载 |
| NF-UNSW-NB15-v2 | ⬇ 待获取 | — | 需代理或手动下载 |

---

## 第一批数据：UCI KDD Cup 1999 / NSL-KDD ✅

- 来源：https://www.unb.ca/cic/datasets/nsl.html
- 原始 KDD Cup：https://kdd.ics.uci.edu/databases/kddcup99/kddcup99.html
- 用途：在小型环境快速验证算法与流水线，不作为主要研究数据。
- 规模：~125K 训练 + ~23K 测试，41 特征，5 大类攻击
- 数据卡：[`data_cards/nsl-kdd.md`](data_cards/nsl-kdd.md)

## 第二批数据：CIC-IDS2017 ✅

- 官方页面：https://www.unb.ca/cic/datasets/ids-2017.html
- 文件：`MachineLearningCSV.zip`（清洗后的流级特征 CSV）
- 规模：~2.8M 记录，85+ 特征，5 天连续流量，6 大类攻击
- 解压后按天分为 5 个 CSV（周一至周五）
- 引用：Sharafaldin, Lashkari, Ghorbani. Toward Generating a New
  Intrusion Detection Dataset and Intrusion Traffic Characterization.
  ICISSp 2018.
- 数据卡：[`data_cards/cic-ids2017.md`](data_cards/cic-ids2017.md)

## 第三批数据：NF-CSE-CIC-IDS2018 / NF-UNSW-NB15（扩展/泛化）⬇

- 来源：UQ Cyber Research Centre
  https://www.cyber.uq.edu.au/project/machine-learning-based-nids-datasets
- 用途：跨数据集泛化评估、统一 NetFlow 特征。
- **国内服务器限制**：CloudStor 托管在澳大利亚，需设置代理或手动下载。
- 数据卡：[`data_cards/nf-cse-cic-ids2018-v2.md`](data_cards/nf-cse-cic-ids2018-v2.md) |
  [`data_cards/nf-unsw-nb15-v2.md`](data_cards/nf-unsw-nb15-v2.md)

## 多阶段攻击数据：按需引入

- S-DAPT-2026 等带阶段标签的合成数据集仅用于多阶段状态建模辅助，
  不与真实流量数据混合。

## 数据量（预估）

| 数据集 | 记录数 | 文件大小 | 下载时间 | 状态 |
|--------|--------|----------|----------|------|
| NSL-KDD | ~125K | ~25 MB | <5分钟 | ✅ |
| CIC-IDS2017 | ~2.8M | ~4 GB (压缩) | 30-60分钟 | ✅ |
| NF-CSE-CIC-IDS2018-v2 | ~8.5M | ~12 GB | 90-180分钟 | ⬇ |
| NF-UNSW-NB15-v2 | ~1.8M | ~3.5 GB | 30-45分钟 | ⬇ |

## 存储建议

- 推荐使用 SSD 存储，至少 100GB 剩余空间（当前 50G 足够现有数据）
- CIC-IDS2017 解压后约 3GB，原始 zip 保留在 `backup/` 目录
- 为每个数据集创建专门目录，便于管理和版本控制
- 原始 zip 文件保留以备重新解压

## 数据预处理流程

### NSL-KDD（可直接加载）
```bash
# NSL-KDD 已是干净 CSV，直接使用
python3 -c "
import pandas as pd
df = pd.read_csv('data/nsl-kdd/KDDTrain.csv', header=None)
print(f'训练集: {len(df)} 条')
"
```

### CIC-IDS2017（解压后加载）
```bash
# 确保已解压
ls data/cic-ids2017/raw/
# 应看到 Monday-Friday 的 5 个 CSV 文件

# 按天加载（推荐，避免内存溢出）
python3 -c "
import pandas as pd
df = pd.read_csv('data/cic-ids2017/raw/Monday-WorkingHours.csv')
print(f'周一: {len(df)} 条, {len(df.columns)} 列')
"
```

### 标准预处理步骤
1. **列名清理**: `df.columns = df.columns.str.strip()`
2. **无穷值处理**: `df.replace([inf, -inf], nan).dropna()`
3. **特征标准化**: `StandardScaler`（排除 IP、Port、Flow ID 等标识列）
4. **标签二值化**: BENIGN → 0，其他 → 1（或保留多类标签）

详细预处理代码见各数据卡片。

## 数据集使用指南

### 快速验证阶段 ✅（使用 NSL-KDD）
```python
import pandas as pd

# 秒级加载，适合频繁调试
COLUMNS = ["duration","protocol_type","service","flag","src_bytes",
           "dst_bytes","land","wrong_fragment","urgent","hot",
           # ... (完整 41 列见 data_cards/nsl-kdd.md)
           "dst_host_srv_rerror_rate", "label", "difficulty"]

df = pd.read_csv('data/nsl-kdd/KDDTrain.csv', header=None, names=COLUMNS)
print(f"训练集: {len(df)} 条")
```

### 主研究阶段 ✅（使用 CIC-IDS2017）
```python
# 完整流水线测试
from experiments.env.state_encoder import StateEncoder
from experiments.search.mcts import MCTS

# 逐日加载（内存友好）
encoder = StateEncoder(input_dim=78)  # 78 维数值特征
mcts = MCTS(encoder=encoder, ...)

# 训练循环使用 data/cic-ids2017/raw/ 下的 CSV
```

### 泛化评估 ⬇（使用 UQ NetFlow，待下载）
```python
# 跨数据集测试模型泛化能力
# 需要先下载 UQ NetFlow 数据
transfer_test = CrossDatasetTest(
    source='cic-ids2017',
    target='nf-cse-cic-ids2018-v2'
)
```

## 常见问题与解决方案

### 下载问题
- **CIC-IDS2017 需注册**: 访问 UNB 官网填写表单后获取真实下载链接，设置 `CIC_CSV_URL` 环境变量
- **UQ NetFlow 无法访问**: CloudStor 在澳洲，国内服务器需代理 `export https_proxy=...`
- **NSL-KDD 自动下载**: 脚本自动尝试多个源，失败时回退到手动下载指引

### 存储问题
- **当前 50G 足够**: 现有 NSL-KDD (25MB) + CIC-IDS2017 (~7GB 含备份) = 约 7GB
- **UQ NetFlow ~15GB**: 需要额外空间，可等主实验完成后再下载
- **清理建议**: `data/cic-ids2017/full_data/` 目录可删除（仅 MachineLearningCSV 足够）

### 使用问题
- **CIC-IDS2017 列名空格**: `df.columns = df.columns.str.strip()`
- **特征差异**: NSL-KDD (41维) 与 CIC-IDS2017 (85维) 特征空间不同，跨数据集实验需映射
- **标签不一致**: 两数据集攻击分类体系不同，需统一映射

## 版本管理

- 每个数据集建立版本标签（v1.0, v2.0等）
- 使用 SHA-256 确保文件完整性
- 在 `data/data_cards/` 记录下载日期、来源校验值
- 建立数据集变更日志，跟踪处理步骤

## 更新频率

- NSL-KDD ✅：静态，无需更新
- CIC-IDS2017 ✅：静态，无需更新
- UQ NetFlow ⬇：定期发布新版本，建议关注官网

## 相关文档

- 详细下载命令与校验流程：[`download_list.md`](download_list.md)
- 数据卡片：[`data_cards/`](data_cards/) 目录
- 自动化脚本：[`scripts/`](scripts/) 目录
- 数据管理指南：[`README.md`](README.md)
