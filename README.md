# Intrusion Defense Game Search

[![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue)](#安装)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-44%20passed-brightgreen)](#测试)

面向 syslog 驱动的网络防御的博弈搜索项目。在同一个五维攻防模型上实现
Minimax、α-β 剪枝、UCT-MCTS、带神经价值网络的 MCTS 和带 LLM 先验的
MCTS，并把同一套算法封装为 HTTP 服务，接入「syslog 监听 → 状态翻译 →
路由器下发」的闭环流水线。

仓库分两半，共享同一份搜索算法实现：

- **`experiments/`** —— 离线博弈树实验。四种搜索算法在同一个 5 维入侵博弈上
  评估，包含参数扫描（sweep）、消融、统计检验和图表。
- **`decision_engine/`**、**`translator/`**、**`controller/`**、
  **`simulation_env/`** —— 同一套算法通过 HTTP 暴露，拼成端到端流水线：
  监听 syslog → 翻译成 5 维状态 → 调用决策引擎 → 渲染路由器 CLI 命令
  （默认 dry-run，真实 SSH 走 `cli_subprocess` 后端）。

决策引擎通过 `sys.path` 直接复用 `experiments/env/intrusion_game.py` 和
`experiments/search/minimax_alpha_beta.py`，因此每种算法只实现一次。

## 目录

- [项目背景](#项目背景)
- [结论](#结论)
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
- [已知限制](#已知限制)
- [TODO](#todo)
- [许可证](#许可证)

## 项目背景

公开的 IDS 流水线每天产生海量告警，但结构化程度很低。SOC 的应对要么靠人工
（慢），要么靠静态规则（脆弱）。而攻防交互在文献中是一个定义良好的二人零和
序贯博弈，求解它的算法也都有成熟的方法。

本仓库要回答的问题：离线博弈树的结果能否真正搬上在线决策流水线？具体而言，
α-β 在 depth=3、1 秒预算内选出的动作，是否和经验分析师的做法属于同一类型？

结论：

- α-β（depth=3）是决策引擎的默认算法。时延低于 Minimax，在 `p ≥ 0.40` 区间胜率高于 UCT-MCTS，每次决策在 1 秒预算内返回。
- 在 α-β 胜率下滑的相变区间 `p ∈ [0.25, 0.40]`，加入小型神经价值网络可将胜率提升约 20 个百分点，代价是单次决策时间升至约 1.8 秒。
- MCTS + LLM 先验可在实验中运行，当前深度下单次决策约 2.5 秒，超出预算。仅作为研究路径保留，不作为生产默认。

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
| `phase` | `{recon, exploit, action, exfil}` | 攻击者杀伤链阶段 |
| `alerts` | `[0, 10]` | 本轮交战累计告警数 |
| `atk_budget`、`def_budget` | `[0, 5]` | 剩余行动预算 |
| `p` | `[0, 1]` | 单动作检测概率。经校准，是最敏感输入 |

动作集合：
`A = {observe, alert, block, isolate, raise_threshold, reassign_resources}`。
零和收益：`R_defender = -R_attacker`。

实现：`experiments/env/intrusion_game.py`。

## 搜索算法

四种算法都在 `experiments/search/` 下，并通过 `decision_engine/` 以 HTTP 暴露。

| 算法 | 思路 | 用途 |
|---|---|---|
| Minimax | 全树展开，无剪枝 | 基线 |
| α-β | 走法排序 + 概率排序 | **在线引擎默认** |
| UCT-MCTS | 200 次模拟，UCB1 选择 | 参考实现 |
| MCTS + 神经价值网络 | 同一 UCT-MCTS，叶节点由小型 MLP 评估 | 研究路径；`p ∈ [0.25, 0.40]` 区间 +20 个百分点 |
| MCTS + LLM 先验 | 根节点扩展由 LLM 先验偏置 | 研究路径；约 2.5 秒/次，超出预算 |

神经价值网络：`experiments/value_network/`。LLM 先验：
`experiments/llm_prior/`。数据校准步骤把公开 IDS 数据集（CIC-IDS2017、
NSL-KDD）映射为 `p`，写出 `experiments/data_calibration/calibration.json`，
引擎启动时读取。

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

主 sweep —— 每行 ≥ 2,940 局对局，相变区间 `p ∈ [0.25, 0.40]`：

| 算法 | 胜率（防御方） | 剪枝 | depth=3 时延 | 是否可生产 |
|---|---|---|---|---|
| Minimax | 随 `p` 变化 | 1× | 约 600 ms | 是（基线） |
| **α-β** | `p ≥ 0.40` 时最优 | 4–5× | **约 150 ms** | **是（默认）** |
| UCT-MCTS | 中等 | 1× | 约 1.2 s（200 次模拟） | 勉强 |
| MCTS + 神经价值网络 | `p ∈ [0.25, 0.40]` 时 +20 个百分点 | — | 约 1.8 s | 研究 |
| MCTS + LLM 先验 | 约 28% | — | 约 2.5 s | 否（超预算） |

完整图表和置信区间在 `experiments/results/`。

端到端样例（默认流水线，`make demo`）：

```
[engine] POST /decide → block   (confidence=0.61, depth=3, nodes=128)
[engine] POST /decide → isolate (confidence=0.74, depth=3, nodes=96)
[engine] POST /decide → alert   (confidence=0.55, depth=3, nodes=64)
[engine] POST /decide → block   (confidence=0.68, depth=3, nodes=112)
[engine] POST /decide → observe (confidence=0.50, depth=3, nodes=48)
[5/5] dispatch=dry_run    elapsed=0.71s
```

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

> 超时说明：`decision_engine/game_model.py::_soft_timeout` 使用 `SIGALRM`。
> Linux 和 macOS 下是真正的软超时。Windows 没有 `SIGALRM`，引擎退化为仅做
> 耗时检查。决策仍会在 `DECISION_TIMEOUT_SEC` 内返回，只是无法在递归中途被
> 取消。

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
`decision_engine/game_model.py::_heuristic_pick` 定义的确定性启发式：

```
phase   alerts   def_budget   detection_prob   action
─────────────────────────────────────────────────────────
0       0..2     any          < 0.30           alert
0       3+       ≥ 1.0        any              block
1       1+       < 1.0        any              observe
1       1+       ≥ 1.0        any              block
2       any      < 2.0        any              alert
2       any      ≥ 2.0        any              isolate
3       any      ≥ 1.5        any              isolate
3       any      < 1.5        any              reassign_resources
fallback                                       observe / raise_threshold
```

这只是回退逻辑。真正的搜索输出在 `DecideResponse.rationale` 字段。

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

- **软超时。** `DECISION_TIMEOUT_SEC=1.0` 是软上界。Linux 用 `SIGALRM`；
  Windows 退化为耗时检查。超时后引擎返回启发式动作（见
  `decision_engine/game_model.py::_heuristic_pick`）而不是 500，流水线不会
  静默中断。
- **引擎安全模式。** `decision_engine/app.py::decide` 捕获所有异常，搜索出错时
  回退为 `observe`、`confidence=0.1`。controller 总能得到合法响应。
- **syslog 轮转。** `SyslogTail` 通过 inode 与大小检查识别轮转和截断。不使用
  mmap，每次轮询都会读取完整增量。GB 级日志建议前置 logrotate。
- **重试。** controller 在 `decide()` 失败时记日志并跳过该行；如需指数退避，
  需在 `DecisionClient` 外部自行实现。
- **可观测性。** 每个 `/decide` 响应都带 `search_stats`（`nodes_visited`、
  `nodes_pruned`、`depth_reached`、`elapsed_sec`、`algorithm`、
  `timeout_hit`）。配合 uvicorn 访问日志和结构化 JSON，可接入 Prometheus 或
  OpenTelemetry。
- **凭据。** `.gitignore` 排除了 `*.key`、`*.pem`、`.env` 及含明文密钥的文档。
  生产环境的 `ROUTER_SSH_KEY` 和 `LLM_API_KEY` 必须由密钥管理器注入，不能提交。

## 已知限制

- `controller/syslog_tail.py` 逐行读取日志，无 mmap 或增量索引；内存随文件
  大小增长。
- `decision_engine/app.py` 捕获所有异常并回退到 `observe`。这是有意的安全
  模式，但会掩盖搜索 bug。用 `search_stats.timeout_hit` 监控。
- 默认 `DISPATCH_BACKEND` 是 `dry_run`。只有切换到 `cli_subprocess` 并填好
  `controller/config.py` 里的 SSH / ACL 模板后，才会接触真实路由器。
- `experiments/` 的输出写到 `experiments/runs/` 和 `experiments/results/`。
  `runs/` 已被 gitignore。分享 sweep 结果时提交图表和汇总 JSON，不要提交
  原始 runs。

## TODO

- `cli_subprocess` 目前只对 mock 测试过。真实 Cisco IOS 和 H3C Comware 设备
  是下一步。
- 神经价值网络不在线更新。下发反馈目前只写日志文件。
- 算法在 `p` 上稳定，但交战内 `p` 漂移的影响还没有严格研究。

## 许可证

MIT —— 见 [`LICENSE`](LICENSE)。
