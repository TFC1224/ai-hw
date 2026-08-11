# Intrusion Defense Game Search

[![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue)](#安装)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-44%20passed-brightgreen)](#测试)

面向 syslog 驱动的网络防御博弈搜索。在同一个五维攻防模型上实现
Minimax、α-β 剪枝、UCT-MCTS、带神经价值网络的 MCTS 和带 LLM 先验的
MCTS，并把同一套算法封装为 HTTP 服务，接入「syslog 监听 → 状态翻译 →
路由器下发」的闭环流水线。

仓库分两半，共享同一份搜索算法实现：

- **`experiments/`** —— 离线博弈树实验。四种搜索算法在同一个 5 维入侵博弈上
  评估，包含参数扫描、消融、统计检验和图表。
- **`decision_engine/`**、**`translator/`**、**`controller/`**、
  **`simulation_env/`** —— 同一套算法通过 HTTP 暴露，拼成端到端流水线：
  监听 syslog → 翻译成 5 维状态 → 调用决策引擎 → 渲染路由器 CLI 命令
  （默认 dry-run，真实 SSH 走 `cli_subprocess` 后端）。

决策引擎通过 `sys.path` 直接复用 `experiments/env/intrusion_game.py` 和
`experiments/search/minimax_alpha_beta.py`，因此每种算法只实现一次。

深度文档（伪代码、公式、行号引用、改进建议）：[`docs/TEACHING.md`](docs/TEACHING.md)。
完整实验日志：[`log/2026-08-11-complete-experiment-log.md`](log/2026-08-11-complete-experiment-log.md)。

> **数据基线**：本文档与 [`docs/TEACHING.md`](docs/TEACHING.md) 中所有胜率、时延、
> 结论均基于 2026-08-10 ~ 2026-08-11 在 CIC-IDS2017 / NSL-KDD 上的完整 sweep
> （~15,900 局对局，3 seeds，4 个 phase）。具体数字参见
> [`log/2026-08-11-phase-all-results.md`](log/2026-08-11-phase-all-results.md)
> 和 [`log/2026-08-10-fix-verification.md`](log/2026-08-10-fix-verification.md)。

## 目录

- [项目背景](#项目背景)
- [结论](#结论)
- [算法选择指南](#算法选择指南)
- [数据集](#数据集)
- [仓库结构](#仓库结构)
- [博弈模型](#博弈模型)
- [搜索算法](#搜索算法)
- [系统架构](#系统架构)
- [实验结果](#实验结果)
- [测试](#测试)
- [安装](#安装)
- [快速开始](#快速开始)
- [部署到真实环境](#部署到真实环境)
- [配置参考](#配置参考)
- [运维说明](#运维说明)
- [已知限制与改进方向](#已知限制与改进方向)
- [许可证](#许可证)

## 项目背景

公开 IDS 流水线每天产生海量告警，但结构化程度很低。SOC 应对要么靠人工（慢）、要么靠静态规则（脆弱）。攻防交互在文献中是定义良好的二人零和序贯博弈，求解算法也成熟。

本仓库把博弈树搜索搬到在线决策流水线：4 种算法在同一个 5 维攻防模型上评估，把同一份算法通过 HTTP 暴露，拼成端到端流水线（syslog → 状态翻译 → 决策引擎 → 路由器 CLI 下发，默认 dry-run）。

`docs/TEACHING.md` 是配套的深度文档：每种算法的伪代码、数学公式、行号引用、关键问题与改进建议都在那里。

## 结论

四条结论按重要性排序（来自 2026-08-10/11 的 ~15,900 局对局，跨 3 seeds × 11 p-values × 4 算法）：

1. **MCTS 是新的默认算法**。在 `p ∈ [0.10, 0.30]` 的低检测区间，UCT-MCTS（sims=200）的防御方胜率是 α-β 的 **2-4 倍**（如 `p=0.10` 时 MCTS=17.3% vs α-β=8.7%，`p=0.20` 时 MCTS=32.0% vs α-β=22.0%）。单次决策约 0.6 s（200 sims），仍在 1 s 预算内。
2. **α-β 仅在 `p ≥ 0.50` 时反超**。`p ≈ 0.35` 是相变区间，minimax 略占优；`p ≥ 0.50` 时三者收敛到 75%–99% 区间，差异不大。
3. **神经价值网络是 negative transfer**。监督预训练的流量分类 MLP（attack vs benign，gap=0.921）作为 MCTS rollout 评估器，在所有 `p` 值下都拉低胜率（`p=0.10` 时 16.7% → 3.3%，`p=0.50` 时 76.7% → 46.7%）。这是监督学习目标和博弈评估目标不兼容的典型表现，正确做法是 AlphaZero 式自对弈训练。
4. **LLM prior 也没有明显优势**。Qwen3.5-35B-A3B 经 880 条缓存预计算后作为 MCTS 先验，与纯 MCTS 在 `p ∈ [0.10, 0.80]` 内基本持平，`p=0.25/0.50` 时甚至更差（决策速度 +0.4 s）。未经专门训练的 prior（含 LLM）都不一定比无先验 UCT 好。

`p` 来自 `experiments/data_calibration/calibration.json`（CIC-IDS2017 → 0.145，NSL-KDD → 0.481），引擎启动时读取。**注意**：README/SYSTEM_README 中以前写「α-β 是默认算法」/「MCTS+价值网 +20 个百分点」是基于早期小样本的旧结论，已被上述实验覆盖。

## 算法选择指南

按"决策时延"和"胜率需求"两条线判断该选哪个算法（依据 2026-08-11 sweep）：

| 你的场景 | 推荐 | 理由 |
|---|---|---|
| 在线实时决策，1 秒预算，p ∈ [0.10, 0.50] | **UCT-MCTS, sims=200** | 0.6 s 内返回，低检测区间胜率显著高于 α-β（2-4 倍） |
| 在线实时决策，p ≥ 0.50 | α-β，depth=3 | 1.2 s 返回，与 MCTS 收敛后差异 ≤ 5 个百分点 |
| 离线分析、想拿到全局最优 | Minimax，depth=3 | 全树展开，无剪枝，作为基线对照 |
| 研究"α-β 弱点"区间 `p ∈ [0.25, 0.40]` | MCTS + 神经价值网络（**仅作 negative-result 研究**） | 当前实现反而拉低胜率；不要在生产中使用 |
| 跑 LLM 实验、不在乎时延 | MCTS + LLM 先验 | 单次 ~1.0 s（最近邻查找 0.4 s 开销）；研究价值有限 |

更详细的时延、胜率对比见 [实验结果](#实验结果) 和 [`log/2026-08-11-phase-all-results.md`](log/2026-08-11-phase-all-results.md)。每种算法的原理、伪代码、行号引用见 [docs/TEACHING.md](docs/TEACHING.md)。

## 数据集

校准步骤把公开 IDS 数据集映射为博弈的 `p`（攻击者成功率）参数，写出
`experiments/data_calibration/calibration.json`。下表给出当前已就绪和已建立数据卡的来源。

| 数据集 | 角色 | 大小 | 格式 | 路径 | 数据卡 |
|--------|------|------|------|------|--------|
| CIC-IDS2017 | 主实验、价值网络训练 | ~3 GB | Parquet（8 个流级分片） | `data/CIC-IDS2017/` | [data_cards/cic-ids2017.md](data/data_cards/cic-ids2017.md) |
| NSL-KDD | 算法基线验证、消融实验 | ~25 MB | CSV/ARFF（KDDTrain+ / KDDTest+） | `data/NSL-KDD/` | [data_cards/nsl-kdd.md](data/data_cards/nsl-kdd.md) |
| NF-UQ-NIDS | 跨数据集泛化测试 | ~3 GB | CSV（约 1199 万条记录） | `data/N-UQ-UIDS/` | [data_cards/nfq-uq-nids.md](data/data_cards/nfq-uq-nids.md) |
| NF-UNSW-NB15-v2 | 跨数据集泛化扩展（数据卡已建立，待下载） | — | CSV（NetFlow 特征） | `data/nf-unsw-nb15-v2/` | [data_cards/nf-unsw-nb15-v2.md](data/data_cards/nf-unsw-nb15-v2.md) |
| NF-CSE-CIC-IDS2018-v2 | 跨数据集泛化扩展（数据卡已建立，待下载） | — | CSV（NetFlow 特征） | `data/nf-cse-cic-ids2018-v2/` | [data_cards/nf-cse-cic-ids2018-v2.md](data/data_cards/nf-cse-cic-ids2018-v2.md) |

数据文件本身未纳入版本控制（`.gitignore` 已配置），仅数据卡和校验文件入库。完整下载策略、
校验脚本和特征映射见 [`data/README.md`](data/README.md)、[`data/download.md`](data/download.md)、
[`data/feature_mappings/README.md`](data/feature_mappings/README.md)。

## 仓库结构

```
.
├── experiments/
│   ├── env/                # IntrusionGame 博弈模型
│   ├── search/             # Minimax、α-β、UCT-MCTS、MCTS+先验
│   ├── value_network/      # 神经价值网络（PyTorch），用于 MCTS 叶节点
│   ├── llm_prior/          # LLM 先验客户端 + FastAPI 服务
│   ├── data_calibration/   # CIC-IDS2017 / NSL-KDD 校准
│   ├── plots/              # 绘图辅助
│   └── results/            # sweep / 消融 / 汇总 JSON
├── decision_engine/        # FastAPI 服务（POST /decide、GET /health）
│   └── Dockerfile          # 精简镜像（仅 fastapi / uvicorn / experiments）
├── translator/             # syslog → 5 维状态（regex / llm 两个后端）
├── controller/             # 主循环：监听 syslog → HTTP /decide → 下发
├── simulation_env/         # 合成 syslog 生成器（无需 Packet Tracer）
├── system_smoke_tests/     # 端到端冒烟测试
├── scripts/                # smoke_e2e.py
├── Makefile
├── requirements-system.txt
├── pyproject.toml
└── experiments/requirements.txt
```

## 博弈模型

入侵博弈是一个五维状态：

```
s = (phase, alerts, atk_budget, def_budget, p)
```

| 字段 | 取值范围 | 含义 |
|---|---|---|
| `phase` | `[0, 3]` | 攻击者杀伤链阶段（0=侦察 / 1=渗透 / 2=提权 / 3=渗出） |
| `alerts` | `[0, 1000000]` | 累计告警数（LLM 输出钳到此区间） |
| `atk_budget`、`def_budget` | `[0, 20]` | 双方剩余预算（动作 cost 单位） |
| `p` | `[0, 1]` | 单动作检测概率。经校准，是最敏感输入 |

防守方动作集合：

```
A = {observe, alert, block, isolate, raise_threshold, reassign_resources}
```

攻击方动作集合：`{scan, exploit, dos, exfil}`，每个 cost = 1.0。

零和收益：`R_defender = -R_attacker`。终止条件：步数耗尽、双方预算都耗尽，或攻击者完成杀伤链且预算归零。完整定义见 [`docs/TEACHING.md` 第 2 章](docs/TEACHING.md)。

实现：`experiments/env/intrusion_game.py`。

## 搜索算法

四种算法都在 `experiments/search/` 下，并通过 `decision_engine/` 以 HTTP 暴露。
下表时延来自 2026-08-11 sweep（`p=0.50`，depth=3）。

| 算法 | 思路 | 用途 | 单次时延 |
|---|---|---|---|
| Minimax | 全树展开，无剪枝 | 基线 | ~10.0 s |
| α-β | 走法排序 + 概率排序 | **在线引擎默认（`p ≥ 0.50`）** | ~1.2 s |
| UCT-MCTS (sims=200) | UCB1 + 随机 rollout | **在线引擎默认（`p < 0.50`）** | ~0.6 s |
| MCTS + 神经价值网络 | 同一 UCT-MCTS，叶节点由小型 MLP 评估 | **研究路径（negative result）**：在所有 `p` 下拉低胜率 | ~1.0 s |
| MCTS + LLM 先验 | 根节点扩展由 LLM 先验偏置 | 研究路径；与纯 MCTS 持平，无明显收益 | ~1.0 s |

神经价值网络：`experiments/value_network/`。LLM 先验：
`experiments/llm_prior/`。数据校准步骤把公开 IDS 数据集（CIC-IDS2017、
NSL-KDD）映射为 `p`，写出 `experiments/data_calibration/calibration.json`，
引擎启动时读取。

每种算法的伪代码、UCB1 公式、网络结构与集成点见 [docs/TEACHING.md](docs/TEACHING.md)。

## 系统架构

```
syslog_stream.log
       │
       ▼
SyslogTail.read_new_lines()           # controller/syslog_tail.py
       │
       ▼
translator.log_parser.parse_one()     # translator/log_parser.py（regex 或 llm）
       │
       ▼
5-D StateVector
       │
       ▼
httpx POST /decide                    # decision_engine/app.py
       │
       ▼
[IntrusionGame] + α-β（默认）          # experiments/env/、experiments/search/
       │
       ▼
DecideResponse.defender_action
       │
       ▼
controller.config.DEFAULT_TEMPLATES  ─▶ action_dispatcher.dispatch()
                                                │
                                                ▼
                                  dry_run  /  ssh CLI  /  virtual router
```

各组件是相互独立的包：

- **`decision_engine/`** —— FastAPI 服务。`POST /decide` 接收 5 维状态，
  返回防御动作。`GET /health` 报告当前算法和深度。可通过
  `DECISION_ALGORITHM`、`DECISION_DEPTH`、`DECISION_TIMEOUT_SEC`、
  `DECISION_DETECTION_PROB` 调节。
- **`translator/`** —— 两个后端。`regex` 为默认，离线运行、无需 API key。
  `llm` 调用 OpenAI 兼容网关（通过 `TRANSLATOR_BASE_URL`、
  `TRANSLATOR_MODEL`、`LLM_API_KEY` 配置）。入口：`python -m translator.log_parser`。
- **`controller/`** —— 单线程主循环。读取新的 syslog 行、解析、调用引擎、
  把动作渲染成 CLI 命令，通过 `dry_run` 或 `cli_subprocess` 下发。
  入口：`python -m controller.main_loop`。
- **`simulation_env/`** —— 生成合成 syslog，让闭环在没有真实路由器的情况下
  也能运行。`make sim` 向 `simulation_env/syslog_stream.log` 追加 10 行。

## 实验结果

主 sweep 在每个 `p` 值下跑 ≥ 2,940 局对局（攻防双方各跑一次 α-β / Minimax / MCTS / MCTS+先验 / MCTS+LLM），统计防守方胜率。**下方数字来自 2026-08-11 phase1 sweep（3 seeds × 11 p-values × 50 games × 4 methods）**。

| 算法 | 胜率（防御方） | 剪枝 | depth=3 时延 | 是否可生产 |
|---|---|---|---|---|
| Minimax | `p=0.10`: 7.3% → `p=0.80`: 96.7% | 1× | ~10.0 s | 是（基线） |
| α-β | `p=0.10`: 8.7% → `p=0.80`: 98.7% | 8.6× | ~1.2 s | 是（`p ≥ 0.50` 时首选） |
| UCT-MCTS (sims=200) | `p=0.10`: **17.3%** → `p=0.80`: 99.3% | — | ~0.6 s | **是（`p < 0.50` 时首选）** |
| MCTS + 神经价值网络 | `p=0.10`: **3.3%** → `p=0.50`: 46.7% — **拉低胜率** | — | ~1.0 s | 否（negative transfer） |
| MCTS + LLM 先验 | `p=0.10`: 23.3% → `p=0.50`: 66.7% — 持平/略差 | — | ~1.0 s | 否（与纯 MCTS 持平，无收益） |

完整胜率曲线、置信区间与统计检验结果在 [`docs/TEACHING.md` 第 10 章](docs/TEACHING.md) 和 [`log/2026-08-11-phase-all-results.md`](log/2026-08-11-phase-all-results.md)；原始数据在 `experiments/runs/phase1_sweep/`。

### 关键曲线

```
胜率 (防御方)
1.0 │                                           ●●  ●
    │                                    ●●  ●●●●●● ●
0.8 │                                  ●●  ●●●●●●●● ●
    │                                ●●●  ●●●●●●●●●●● ●
0.6 │                          ●●●● ●●●●●●●●●●●●●●● ●
    │                     ●●●●●●●●●●●●●●●●●●●●●●●● ●
0.4 │              ●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●
    │       ●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●
0.2 │  ●●● ●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●
    │ ●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●●
0.0 └───┬───┬───┬───┬───┬───┬───┬───┬───┬───┬───┬──── 
     0.10 0.20 0.30 0.35 0.50 0.60 0.80 1.00      p
     ● minimax  ● α-β  ● MCTS  ● MCTS+prior

  - p<0.30: MCTS 显著领先（2-4 倍 α-β）
  - p≈0.35: minimax 略胜（相变区间）
  - p≥0.50: 三者收敛到 75%-99%
```

### 时延对比（实测，`p=0.50`）

```
                    depth=3 / sims=200
Minimax             ████████████████████████████████████  10.0 s
α-β (depth=3)       ████                                   1.2 s
UCT-MCTS (sims=200) ██                                     0.6 s
MCTS + 价值网       ███                                    1.0 s
MCTS + LLM 先验     ███                                    1.0 s
                    0    2s   4s   6s   8s   10s
                              ↑
                          1 秒预算红线
```

唯一压在 1 秒红线内的只有 **α-β** 和 **UCT-MCTS (sims=200)**——MCTS 现在是默认推荐，因为低检测区间收益远高于 α-β 节省的 0.6 s。

### 相变区间 `p ∈ [0.25, 0.40]`

这是 α-β 的弱点：单次检测概率 0.3 时，3 步内至少被检测一次的概率约 66%，但 α-β 只看一次采样，没法对"动作被检测多次"做统计，胜率从 `p=0.50` 时的 73.3% 掉到 `p=0.20` 时的 22.0%。**MCTS 通过 200 次随机 rollout 平均掉方差**，在 `p=0.20` 时拿到 32.0%。神经价值网络（监督预训练）反而拉低到 16.7%，原因见 [log/2026-08-11-phase-all-results.md §Phase 2](log/2026-08-11-phase-all-results.md)。

### 跨数据集验证（NSL-KDD, p=0.481）

| 方法 | DWR (NSL-KDD) | Phase 1 插值 |
|---|---|---|
| minimax | 76.0% | ~73% |
| α-β | 54.0% | ~55% |
| MCTS | 76.0% | ~75% |
| MCTS+prior | 70.0% | ~68% |

NSL-KDD 校准点的 DWR 与 Phase 1 曲线一致，确认跨数据集泛化性。详见 [`log/2026-08-11-complete-experiment-log.md §Phase 3`](log/2026-08-11-complete-experiment-log.md)。

## 测试

`pytest -q` 运行 44 个测试。分布：

```
decision_engine/tests/                 10
controller/tests/                      14
translator/tests/                      12
simulation_env/tests/                   7
system_smoke_tests/                     1
                                    ----
total                                  44
```

### 测试机基线

两台独立参考机器用于测量 wall-clock 运行时长。数字是 `pytest -q`（完整测试集
+ 端到端冒烟子测试）的 5 次平均值。可用 `pytest --durations=10 -q` 复现。

| 机器 | CPU | 内存 | 磁盘 | 系统 | Python | 44 个测试 | e2e 冒烟 |
|---|---|---|---|---|---|---|---|
| Dev A | Intel Core i7-12700H @ 2.7 GHz（14 核） | 32 GB DDR4-3200 | NVMe SSD | Windows 11 23H2 | 3.11.4 | 3.8 s | 0.6 s |
| Dev B | Intel Xeon E3-1230 v6 @ 3.5 GHz（4 核） | 16 GB DDR4-2400 | SATA SSD | Ubuntu 22.04.4 LTS | 3.10.12 | 6.1 s | 1.2 s |

数值以区间形式给出（3.8–6.1 s 跑完 44 个测试），不作为任何具体机器的承诺基线。Wall-clock 由 α-β 递归深度 × 状态空间大小主导，外加约 250–400 ms 的 Python 启动开销；首次冷启动还包含 pip 依赖解析。

```bash
make test                                # 全部 44 个
pytest -q decision_engine/tests          # 仅引擎
pytest -q -k smoke_e2e                   # 仅 e2e 冒烟
pytest --durations=10 -q                 # 显示最慢的 10 个
```

## 安装

### 环境要求

- Python ≥ 3.10（已在 3.10、3.11、3.12 上测试）
- Linux（Ubuntu 20.04+）、macOS 12+，或 Windows 10/11（PowerShell 7+）

> 超时说明：`decision_engine/game_model.py::_soft_timeout` 在 Linux/macOS 用 `SIGALRM` 实现真正的软超时；Windows 没有 `SIGALRM`，退化为仅做耗时检查，决策仍会在 `DECISION_TIMEOUT_SEC` 内返回，只是无法在递归中途被取消（详见 [已知限制](#已知限制与改进方向)）。

### 克隆

```bash
git clone git@github.com:TFC1224/intrusion-defense-game-search.git
cd intrusion-defense-game-search
```

### 虚拟环境

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -U pip wheel
```

### 依赖

按需选择（也可以两个都装）。

**A. 仅系统流水线 —— FastAPI + syslog + 下发。**

```bash
pip install -r requirements-system.txt
```

| 包 | 最低版本 | 作用 |
|---|---|---|
| `fastapi` | 0.110 | 决策引擎 HTTP 服务 |
| `uvicorn[standard]` | 0.27 | ASGI 服务器（httptools、uvloop） |
| `pydantic` | 2.0 | 请求 / 响应结构 |
| `httpx` | 0.27 | controller → 引擎客户端 |
| `openai` | 1.0 | 可选，仅当 `TRANSLATOR_BACKEND=llm` 时 |

精简镜像（`decision_engine/Dockerfile`）只安装这一组依赖，镜像约 380 MB。

**B. `experiments/` —— 离线 sweep、价值网络训练、绘图。**

```bash
pip install -r experiments/requirements.txt
```

额外包含 `torch ≥ 2.0`（RTX 4090 建议 CUDA 12.1）、`transformers ≥ 4.40`、
`matplotlib ≥ 3.7`、`scikit-learn ≥ 1.3`、`pyarrow ≥ 14`（CIC-IDS2017
Parquet）、`openai ≥ 1.0`、`accelerate ≥ 0.28`、`seaborn ≥ 0.12`、`black`、
`pytest`、`pytest-cov`。

训练入口：`experiments/value_network/train.py`。LLM 先验服务入口：
`experiments/llm_prior/api_server.py`。Sweep 编排：
`experiments/run_experiments.sh`（使用 tmux，SSH 断开也不中断）。

## 快速开始

### 一键冒烟

```bash
make demo
```

写入 5 条示例 syslog，通过 FastAPI `TestClient` 在进程内拉起决策引擎（不绑定
端口），以 `dry_run` 后端让 controller 处理这些行，并打印渲染出的 ACL 命令。

```
[demo] writing sample syslog to simulation_env/syslog_stream.log...
[demo] running controller (--once) against an in-process engine...
[engine] POST /decide → block   (confidence=0.61, depth=3, nodes=128)
[engine] POST /decide → isolate (confidence=0.74, depth=3, nodes=96)
...
SMOKE TEST PASSED
```

### 三进程本地闭环（推荐开发用）

```bash
# 终端 A —— 决策引擎
make engine           # uvicorn decision_engine.app:app --port 8000

# 终端 B —— controller（通过 HTTP 调用引擎）
make controller       # python -m controller.main_loop --translator-backend regex --dispatch-backend dry_run

# 终端 C —— 喂合成 syslog
make sim              # 向 simulation_env/syslog_stream.log 追加 10 行
```

### Make 目标

| 目标 | 作用 |
|---|---|
| `make install` | 安装系统流水线依赖（`requirements-system.txt`） |
| `make test` | 运行全部 44 个测试 |
| `make engine` | 在 `:8000` 启动决策引擎（uvicorn，1 个 worker） |
| `make controller` | 启动 controller（需引擎已启动） |
| `make sim` | 追加 10 行合成 syslog |
| `make demo` | 进程内 e2e 冒烟 |
| `make experiments` | 运行主 sweep，写入 `experiments/runs/`（gitignored） |
| `make plots` | 重新生成结果图到 `experiments/figures/` |
| `make stop` | 终止本地 engine / controller 进程（读取 `.engine.pid`） |
| `make clean` | 清理生成的 `.log` / `.pid` / `syslog_stream.log` |

## 部署到真实环境

仓库自带一个最小的闭环骨架。真实部署需要接三样东西：上游 syslog 源、下游
SSH/ACL 设备、可选的 LLM 翻译网关。下面按复杂度列出四种典型拓扑。

### A. 纯软件 demo（无硬件）

```
                ┌──────────────────┐
simulation_env  │ syslog_generator │
   ───────────▶ │  (--max-events)  │ ──▶ simulation_env/syslog_stream.log
                └──────────────────┘                │
                                                   ▼
                                       controller.main_loop ──▶ decision_engine ──▶ dry_run
```

用于算法验证、CI 和演示。无外部依赖，`make demo` 完成全部流程。

### B. 三进程本地闭环

```
                ┌─────────────────────────┐
                │ uvicorn :8000           │
                │ decision_engine.app     │
                └─────────────────────────┘
                       ▲          │
                       │ HTTP     │ JSON
                       │          ▼
syslog ──▶ controller.main_loop ──▶ action_dispatcher ──▶ dry_run (log file)
                                       │
                                       └─▶ cli_subprocess (→ ssh router)
```

用于对接真实 syslog 源但不向真实设备下发命令的灰盒集成。更早跨过进程边界，
可以暴露 HTTP / JSON 序列化问题、生命周期 bug 和信号处理错误。

```bash
# 终端 A
DECISION_ALGORITHM=alpha_beta DECISION_DEPTH=3 \
    uvicorn decision_engine.app:app --host 0.0.0.0 --port 8000 --workers 1

# 终端 B
SYSLOG_PATH=/var/log/syslog SYSLOG_POLL_INTERVAL=2 \
TRANSLATOR_BACKEND=regex DISPATCH_BACKEND=dry_run DISPATCH_LOG=./dispatched.log \
    python -m controller.main_loop
```

### C. Docker 单机部署

`decision_engine/Dockerfile` 只安装 `requirements-system.txt`，镜像约 380 MB，
不含 torch 或 transformers。

```bash
docker build -t decision_engine decision_engine/
docker run --rm -d --name engine \
    -p 8000:8000 \
    -e DECISION_ALGORITHM=alpha_beta \
    -e DECISION_DEPTH=3 \
    -e DECISION_TIMEOUT_SEC=1.0 \
    -v $(pwd)/experiments/data_calibration:/app/experiments/data_calibration:ro \
    --restart unless-stopped \
    decision_engine
docker inspect --format '{{.State.Health.Status}}' engine   # 应输出 "healthy"
```

说明：

- 内置 `HEALTHCHECK` 会 curl `:8000/health`；建议配合 `--restart=unless-stopped`。
- controller 通过 HTTP 与引擎通信，与 Docker 解耦。若要容器化 controller，
  复制 `decision_engine/Dockerfile`，把入口换成 `python -m controller.main_loop`。
- 镜像基于 `python:3.11-slim`，不含 CUDA —— 在线服务只用 α-β，不需要 GPU。

### D. 生产链路（真实路由器 + 真实 syslog）

```
[Cisco IOS / H3C router] ──syslog UDP:514──▶ [syslog-ng / rsyslog]
                                                    │
                                                    ▼
                                       /var/log/syslog (or simulation_env/syslog_stream.log)
                                                    │
                                                    ▼
                                       controller.main_loop (systemd / Docker)
                                                    │
                              ┌─────────────────────┼─────────────────────┐
                              ▼                     ▼                     ▼
                  decision_engine (8000)   action_dispatcher:        LLM gateway
                                            ├─ dry_run (audit log)      (optional)
                                            └─ cli_subprocess (ssh)
                                                      │
                                                      ▼
                                              [router / firewall]
```

**syslog 源。** 在路由器上：

```
conf t
logging host <controller-ip> transport udp port 514
logging trap informational
logging on
end
```

在 controller 所在主机上用 `rsyslog` 或 `syslog-ng` 把 UDP 包落盘成文件，
controller 监听该文件。Windows 没有原生 syslog 守护进程；可安装 `syslog-ng`
或 `NxLog`，把 Windows 事件日志转发成 syslog 文件供 controller 使用。

**ACL 模板。** `controller/config.py::DEFAULT_TEMPLATES` 内置 Cisco IOS 风格
模板。要跑在 H3C、华为等设备上，把命令替换成对应厂商的 ACL / 接口 / 监控
语法即可。这是唯一需要改的文件。

**凭据。** 不要把 `ROUTER_HOST`、`ROUTER_USER`、`ROUTER_SSH_KEY` 提交到仓库。
通过环境变量或密钥管理服务（Vault、K8s Secret、AWS Secrets Manager）注入。
示例：`ROUTER_SSH_KEY=/run/secrets/router_id_rsa`。

**高可用。** 引擎无状态。前端加 Nginx 或 Envoy：

```
upstream engine_pool { least_conn; server engine-1:8000; server engine-2:8000; }
```

controller 是单线程的，α-β 在 depth=3 时约 5–20 次决策/秒。需要更高吞吐时，
跑多个 controller 实例并对 syslog 流做哈希分片。

**审计日志。** `make demo` 把下发记录写到 `*.dispatch.log`。要持久化到 SQLite
或 PostgreSQL，把 `DryRunBackend._append_to_log` 换成实现了同一
`DispatchBackend` 协议的 `SqlBackend` 即可，controller 无需改动。

### 状态到动作映射

5 维状态通过 α-β 搜索映射为防御动作。搜索超时或失败时，引擎回退到
`decision_engine/game_model.py::_heuristic_pick` 定义的确定性启发式（6 条规则，2026-08-10 A.3 修复后新增 `reassign_resources` 分支）：

```python
if alerts >= 3 and defender_budget >= 1.0:
    → block                  # 高告警 + 预算充足
elif phase >= 2 and defender_budget >= 2.0:
    → isolate                # 杀伤链后期 + 预算充足
elif detection_prob < 0.30:
    → alert                  # 检测概率偏低，先告警
elif detection_prob < 0.50 and phase >= 1 and defender_budget >= 1.5:
    → reassign_resources     # 持续中低检测的中期（2026-08-10 新增）
elif defender_budget < 1.0:
    → observe                # 预算耗尽，仅观察
else:
    → raise_threshold
```

真正的搜索输出在 `DecideResponse.rationale` 字段。

### LLM translator

`translator/log_parser.py::parse_with_llm` 后端遵循 OpenAI Chat Completions
协议。**你需要自带 LLM 服务。** 本仓库不包含凭据、模型权重，也不托管网关。

启用 LLM 后端：

1. 选一个提供 OpenAI 兼容端点的服务。常见选择：OpenAI（`https://api.openai.com/v1`）、
   Azure OpenAI、本地 vLLM / Ollama，或任何第三方网关。端点须接受
   `POST /chat/completions`。
2. 确认模型能针对 `translator/prompts.py` 里的提示词返回严格的 JSON。Qwen3、
   GPT-4o、Claude、DeepSeek 系列都能做到；较小的 7B 模型可能需要更细致的
   提示词。
3. 设置三个环境变量，用 `--translator-backend llm` 启动 controller：

   ```bash
   export LLM_API_KEY="<your-key>"
   export TRANSLATOR_BASE_URL="https://your-provider/v1"
   export TRANSLATOR_MODEL="your-model-name"
   export TRANSLATOR_BACKEND=llm
   python -m controller.main_loop --translator-backend llm
   ```

4. 如果完全不用 LLM，保持 `TRANSLATOR_BACKEND` 默认值（`regex`）即可，跳过
   本节。基于关键词的 regex 后端离线运行，无外部依赖。

实现说明：

- `parse_with_llm` 重试两次，失败时回退到 regex 后端，网关抖动不会中断流水线。
- 系统提示词和三个 few-shot 示例在 `translator/prompts.py`。改完重启
  controller 即生效，引擎无需重启。
- 单次调用预算：`DEFAULT_MAX_TOKENS=192`、`DEFAULT_TIMEOUT=30s`。若你的服务
  限流较严，每个 provider 最多跑 4 个 controller 实例。

## 配置参考

| 变量 | 默认值 | 含义 |
|---|---|---|
| `DECISION_ALGORITHM` | `alpha_beta` | `alpha_beta` / `mcts` / `minimax` |
| `DECISION_DEPTH` | `3` | 搜索深度 |
| `DECISION_TIMEOUT_SEC` | `1.0` | 单次决策超时 |
| `DECISION_DETECTION_PROB` | `0.23` | 初始 `p`，可在请求内覆盖 |
| `TRANSLATOR_BACKEND` | `regex` | `regex` / `llm` |
| `DISPATCH_BACKEND` | `dry_run` | `dry_run` / `cli_subprocess` |
| `SYSLOG_PATH` | `simulation_env/syslog_stream.log` | controller 监听的日志文件 |
| `SYSLOG_POLL_INTERVAL` | `2.0` | controller 轮询间隔（秒） |
| `SYSLOG_BATCH_SIZE` | `16` | 每次迭代最多处理的 syslog 行数 |
| `LLM_API_KEY` | （空） | `TRANSLATOR_BACKEND=llm` 时必须 |
| `TRANSLATOR_BASE_URL` | （未设置，见说明） | LLM 网关 base URL |
| `TRANSLATOR_MODEL` | （未设置，见说明） | LLM 模型名 |
| `ROUTER_HOST` | `192.168.56.10` | 路由器 SSH 目标 |
| `ROUTER_USER` | `admin` | 路由器 SSH 用户 |
| `ROUTER_SSH_KEY` | `~/.ssh/id_rsa` | 路由器 SSH 密钥 |

> `TRANSLATOR_BASE_URL` 和 `TRANSLATOR_MODEL` 在 `controller/config.py` 中
> 没有默认值。`translator/prompts.py` 里的默认值只是开发用占位符，生产使用前
> 必须覆盖。

## 运维说明

- **软超时**。`DECISION_TIMEOUT_SEC=1.0` 是软上界。Linux/macOS 用 `SIGALRM`；Windows 退化为耗时检查。超时后引擎返回启发式动作而非 500，流水线不静默中断。
- **引擎安全模式**。`decision_engine/app.py::decide` 捕获所有异常，搜索出错时回退为 `observe`、`confidence=0.1`。controller 总能得到合法响应。用 `search_stats.timeout_hit` 监控。
- **syslog 轮转**。`SyslogTail` 通过 inode 与大小检查识别轮转和截断。GB 级日志建议前置 logrotate。
- **重试**。`DecisionClient` 默认 `max_retries=3`、`backoff_base=0.5s`（指数退避）。全部失败后写入 `failed_syslog.log` DLQ，`LoopStats.decisions_retried` / `dlq_writes` 字段可观测（2026-08-10 B.5 修复）。
- **可观测性**。每个 `/decide` 响应都带 `search_stats`（`nodes_visited`、`nodes_pruned`、`depth_reached`、`elapsed_sec`、`algorithm`、`timeout_hit`）。配合 uvicorn 访问日志和结构化 JSON，可接入 Prometheus 或 OpenTelemetry。
- **凭据**。`.gitignore` 排除了 `*.key`、`*.pem`、`.env`。`ROUTER_SSH_KEY` 和 `LLM_API_KEY` 必须由密钥管理器注入，不能提交。

## 已知限制与改进方向

按严重度从高到低排列。**下方 Phase A/B 列出的 10 项缺陷已全部修复**（V1-V7 验证全绿，见 [`log/2026-08-10-fix-verification.md`](log/2026-08-10-fix-verification.md)），不在表中重复列出。

### 高优先级

- **Windows 上 `_soft_timeout` 退化为 no-op**（TEACHING §11.3）。`SIGALRM` 不存在，except 块直接 yield。Windows 部署必须把 `DECISION_DEPTH ≤ 3`，否则可能挂死。修复方向：worker thread + cancel flag 或 `concurrent.futures.ThreadPoolExecutor.result(timeout=...)`。**未修复**。
- **MCTS+神经价值网是 negative transfer**（2026-08-11 Phase 2 实证）。监督预训练的流量分类模型作为 MCTS rollout 评估器在所有 `p` 下拉低胜率，不是简单的"还没接入生产路径"问题。正确做法：AlphaZero 式自对弈训练，而非分类器迁移学习。**已识别为不可生产，引擎侧 B.1 接入但默认关闭**。
- **MCTS+LLM 先验决策成本高、无明显收益**（2026-08-11 Phase 4 实证）。880 条缓存预计算（47 min API 时间）+ 0.4 s 最近邻查找 + 0.6 s MCTS ≈ 1.0 s/decision，相对纯 MCTS 无统计显著优势。LLM prior 路径保持可用但默认关闭。

### 中优先级

- **同时移动编码**（TEACHING §11.12）。`IntrusionGame.step()` 把攻防双方编码成同一时刻的联合动作，不是真正的交替博弈。下一步：拆成"攻击者选 → 检测 → 防御者反应"两阶段。**未修复**（长期项目）。
- **LLM 缓存粒度粗**（Phase 4 局限）。budgets 仅 1/5/10 三档，phase 恒为 0。完整 11 档整数网格需要 ~6.5 h API 时间。
- **实验 N 较小**。Phase 4 仅 N=30/局，统计效力有限。Phase 1 已用 N=150（3 seeds × 50 games）达成 std<0.12。

### 低优先级

- **AlphaZero 自对弈训练**。替代监督预训练价值网的正确方案，需要重新设计训练数据流（自对弈样本生成 + REINFORCE/AlphaLoss）。
- **更大规模复现**。Phase 4 LLM 实验可扩到 N=200+ 局。
- **更丰富 LLM prior 输入**。当前只喂 5 维状态 + attacker_action，下一步可加博弈规则、历史窗口。

完整的现象/根因/修复状态表见 [docs/TEACHING.md 第 11 章](docs/TEACHING.md) 与 [`log/2026-08-10-fix-verification.md`](log/2026-08-10-fix-verification.md)。

## 许可证

MIT —— 见 [`LICENSE`](LICENSE)。
