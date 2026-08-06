# 网络入侵检测攻防博弈：搜索算法对比实验

[![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](experiments/requirements.txt)
[![PyTorch](https://img.shields.io/badge/PyTorch-2.0%2B-ee4c2c.svg)](experiments/requirements.txt)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](#许可证)

---

## 项目简介

本项目将网络入侵检测中的攻防交互建模为**离散时间二人零和序贯博弈**，在同一环境接口下系统对比
**极小极大搜索（Minimax）、α-β 剪枝、UCT-MCTS 以及引入神经价值网络 / 大模型先验的搜索增强方法**，
从胜率、决策耗时与搜索节点数等维度量化各算法的适用边界。

环境参数受 **CIC-IDS2017** 数据集的类别分布与流量基率启发（攻击占比约 14.5%）。

---

## 核心问题建模

| 要素 | 定义 |
|------|------|
| **博弈类型** | 二人零和序贯博弈，攻击者最大化收益，防守者最大化收益的相反数 |
| **状态** | 攻击阶段（4 阶段：侦察 / 渗透 / 提权 / 渗出）、累计告警数、当前检测概率 `p`、剩余攻防预算 |
| **攻击者动作** | 4 类原型动作：`scan`、`exploit`、`dos`、`exfil` |
| **防守者动作** | 6 类：`observe`、`alert`、`block`、`isolate`、`raise_threshold`、`reassign_resources` |
| **收益函数** | 漏报损失 − 误报成本 − 防御代价，统一为攻击者视角的零和收益 |
| **终止条件** | 攻击者达成目标（渗出成功）或任意一方预算耗尽，达到最大阶段数 |
| **环境接口** | `reset / legal_actions / step / is_terminal / render / clone`（`experiments/env/intrusion_game.py`） |

---

## 算法概览

| 算法 | 文件 | 角色 |
|------|------|------|
| Negamax Minimax | [`experiments/search/minimax_alpha_beta.py`](experiments/search/minimax_alpha_beta.py) | 完备搜索基线 |
| α-β 剪枝 | [`experiments/search/minimax_alpha_beta.py`](experiments/search/minimax_alpha_beta.py) | 剪枝效率基线 |
| UCT-MCTS | [`experiments/search/mcts.py`](experiments/search/mcts.py) | 大动作空间基线 |
| MCTS + 启发式先验 | [`experiments/search/mcts.py`](experiments/search/mcts.py) + `heuristic.py` | 启发式 policy prior |
| MCTS + GPU 价值网络 | [`experiments/value_network/torch_value_net.py`](experiments/value_network/torch_value_net.py) | 神经 rollout 评估 |
| MCTS + LLM 先验 | [`experiments/llm_prior/client.py`](experiments/llm_prior/client.py) | 大模型 policy prior |
| 校准博弈环境 | [`experiments/env/calibrated_game.py`](experiments/env/calibrated_game.py) | 数据驱动的参数 |
| 统一入口 | [`experiments/run_ablation.py`](experiments/run_ablation.py) | 4 种方法对比入口 |

---

## 关键发现

1. **检测概率是攻防胜负的决定性因素**，博弈胜负的相变区域位于 `p ∈ [0.25, 0.40]`；
   在 9 个检测概率配置下共完成 ≥2,940 局（核心相变区扩样至 `n ≥ 150`）。
2. **神经价值网络的条件依赖性**：作为 rollout 评估器在相变窗口可提升防守方胜率（DWR）约 20 个百分点，
   但作为动作先验反而会降低 DWR 约 10 个百分点。
3. **α-β 剪枝效率优势稳健**：在所有配置下保持稳定的 4-5x 节点数剪枝效率，
   `Minimax` 在高检测概率下（`p ≥ 0.40`）防守方胜率最优。
4. **大模型先验的局限性**：在简化零和博弈中，`Qwen3-8B` 先验的防守方 DWR 仅为 28%，
   验证了 LLM 作为 policy prior 在严格对抗场景下需要谨慎设计。

---

## 训练数据

本项目使用 3 份公开入侵检测数据集用于**环境参数校准**与**神经价值网络训练**。
仓库**不包含**原始数据，按下表自行下载：

| 数据集 | 用途 | 下载方式 |
|--------|------|----------|
| CIC-IDS2017 | 主校准集（检测概率、攻击类别分布） | `data/CIC-IDS2017/dataset_inf.txt` 内有指引 |
| NSL-KDD | 对照校准集（基线） | `data/NSL-KDD/dataset_inf.txt` 内有指引 |
| N-UQ-UIDS | 鲁棒性测试集（不确定流量场景） | `data/N-UQ-UIDS/dataset_inf.txt` 内有指引 |

数据集下载清单与数据卡详见 [`data/download.md`](data/download.md) 与 [`data/data_cards/`](data/data_cards/)。
校准脚本 [`experiments/data_calibration/calibrate.py`](experiments/data_calibration/calibrate.py) 会输出
[`calibration.json`](experiments/data_calibration/calibration.json)，供 `CalibratedGame` 读取。

---

## 环境配置

### 系统要求

- **Python** 3.11 或更高版本
- **操作系统**：Linux（推荐 Ubuntu 22.04）/ macOS / Windows 11
- **GPU**（可选）：NVIDIA GPU，CUDA 12.1，≥ 8 GB 显存（用于价值网络训练与 GPU rollout）
- **CPU 实验**：任何现代多核 CPU 均可运行全部算法实验（仅训练价值网络需要 GPU）

### 安装步骤

```bash
# 1. 克隆仓库
git clone https://github.com/TFC1224/ai-hw.git
cd ai-hw

# 2. 创建虚拟环境（推荐）
python -m venv .venv
source .venv/bin/activate          # Linux / macOS
# .venv\Scripts\activate           # Windows PowerShell

# 3. 安装依赖
pip install -r experiments/requirements.txt

# 4. （可选）下载数据集并执行校准
python -m experiments.data_calibration.calibrate
#  产出 experiments/data_calibration/calibration.json
```

## 快速复现

> 所有命令假设已 `cd` 到仓库根目录并激活虚拟环境。

### 冒烟测试（约 30 秒）

```bash
python -m experiments.run_ablation --num-games 3 --depth 3 --simulations 50
```

### 主实验：4 种搜索方法对比（Minimax / α-β / MCTS / MCTS+Prior）

```bash
python -m experiments.run_ablation --num-games 30 --depth 3 --simulations 200
```

### 启用校准环境 + GPU 价值网络 + LLM 先验

```bash
python -m experiments.run_ablation \
    --num-games 30 --depth 3 --simulations 200 \
    --calibrated --gpu --llm-prior
```

### 深度消融实验

```bash
for d in 2 3 4 5; do
    python -m experiments.run_ablation --num-games 20 --depth $d --simulations 200 \
        --output experiments/runs/ablation_depth_${d}
done
```

### 完整实验流水

```bash
bash experiments/run_experiments.sh
```

### 神经价值网络训练（可选，需 GPU）

```bash
python -m experiments.value_network.train
# 产出 experiments/value_network/value_net.pt 与 train_log.txt
```

### 生成结果图表

```bash
python -m experiments.figures
# 图表写入 experiments/figures/*.png
```

完整实验说明与参数列表见 [`experiments/README.md`](experiments/README.md)。

---

## 许可证

本项目代码以 **MIT 许可证**发布。

---

## 反馈与贡献

欢迎通过 GitHub Issues 提交问题与改进建议。
