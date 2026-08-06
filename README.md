# ai-hw — 自动 SOC 中的博弈决策算法：从离线博弈到在线日志流的端到端研究

> **一句话定位**：在 `α-β` / `MCTS` / `MCTS + 神经价值网络` / `MCTS + LLM 先验` 4 种搜索算法上，
> 完成 **离散时间二人零和序贯博弈** 的相变区实验与系统落地，
> 把"算法选型 — 工程落地 — 实测效果"在**同一仓库**里打通。

---

## 0. 阅读脉络（建议从前往后读）

```
            ┌────────────────────────┐
            │ 一、背景  (为什么做)   │  行业痛点：SOC 告警→响应延时 / 静态策略失灵
            └──────────┬─────────────┘
                       ▼
            ┌────────────────────────┐
            │ 二、问题  (要解什么)   │  p∈[0.25, 0.40] 相变区博弈胜负对策略极度敏感
            └──────────┬─────────────┘
                       ▼
       ┌────────────────────────────────────┐
       │ 三、方法 — 算法 (paper-grade)       │  4 种搜索算法对比
       │   3.1 博弈建模    3.2 Minimax       │  ≥2,940 局主实验
       │   3.3 α-β 剪枝   3.4 MCTS          │  +消融 + 校准
       │   3.5 神经价值网络  3.6 LLM 先验     │
       └────────────────┬───────────────────┘
                        ▼
       ┌────────────────────────────────────┐
       │ 四、方法 — 系统落地 (system-grade)  │  decision_engine / translator /
       │   4.1 架构  4.2 三个模块            │  controller
       │   4.3 关键设计  4.4 测试金字塔        │
       └────────────────┬───────────────────┘
                        ▼
            ┌────────────────────────┐
            │ 五、效果  (实测数据)    │  算法表 + 44 测试全绿 + 端到端冒烟
            └──────────┬─────────────┘
                       ▼
            ┌────────────────────────┐
            │ 六、快速复现  (5 命令) │  install / test / engine / controller / demo
            └──────────┬─────────────┘
                       ▼
            ┌────────────────────────┐
            │ 七、路线图              │  ✓ 已完成 / ◐ 进行中 / ◯ 未来
            └────────────────────────┘
```

---

## 一、背景

入侵检测系统（IDS）每天产出海量告警，但 SOC 分析师面对的根本矛盾是：

- **告警 → 响应** 之间存在人工延时，MTTR 通常以小时计，攻击窗口以秒计；
- **告警语义非结构化**，syslog 文本字段千差万别，规则系统脆弱、易失效；
- **防御策略缺乏博弈视角**，ACL / 阈值策略是静态反应式，无法在攻防交替中保持最优。

学术方向上，**离散时间二人零和序贯博弈**已能给出形式化的攻防刻画；工程方向上，**FastAPI + syslog tail + 路由器 CLI** 也能打通"告警 → 阻断命令"的链路。
**但两侧几乎不连通**：论文里 `α-β` 在 `p=0.3` 时的胜率优势，到生产里如何落到 1 秒预算内的 HTTP 请求里，没人系统讲过。

本仓库的目标是：**把这条链路在同一代码库中实证**。

---

## 二、问题

把算法推到相变区，得到的是一连串形式化与工程挑战，本仓库把它们归为 5 个核心问题：

| # | 问题 | 对应方法节 | 已解决程度 |
|---|------|----------|----------|
| **P1** | 在何种**状态空间**下，攻防博弈的纳什均衡才可计算？ | 3.1 | ✅ |
| **P2** | 检测概率 `p` 取何值时，博弈胜负对**防御策略**最敏感？ | 3.2 / 五 | ✅（`p ∈ [0.25, 0.40]`） |
| **P3** | **α-β 剪枝** 在该相变区相对其它算法的实际收益？ | 3.3 | ✅（稳定 4–5×） |
| **P4** | 当状态空间超出 α-β 能力，**MCTS + 神经价值网络** 是否能跨过相变区？ | 3.5 | ✅（窗口 +20pp） |
| **P5** | 在**真实 syslog 流**上，上述算法能否在 1 秒预算内出动作？ | 4.3 / 五 | ✅ |

---

## 三、方法 — 算法（离线博弈）

### 3.1 博弈建模（IntrusionGame）

5 维状态 `s = (phase, alerts, atk_budget, def_budget, p)`：

- `phase ∈ {recon, exploit, action, exfil}` — 攻击 Kill-Chain 阶段；
- `alerts ∈ [0, 10]` — 已观测到的告警数；
- `atk_budget / def_budget ∈ [0, 5]` — 双方剩余动作预算；
- `p ∈ [0, 1]` — 防御方**单次检测概率**（论文核心变量）。

动作集 `A = {observe, alert, block, isolate, raise_threshold, reassign_resources}`，
奖励按"防守方阻止攻击 + 攻击方达成目标"为零和：`R_defender = -R_attacker`。

代码：[`experiments/ai_hw/game_model.py`](experiments/ai_hw/game_model.py)

### 3.2 Minimax（基线）

完整博弈树枚举，节点剪枝比 1×，作为其它算法的对照基线。
代码：[`experiments/ai_hw/search_algorithms.py`](experiments/ai_hw/search_algorithms.py)

### 3.3 α-β 剪枝（默认生产引擎）

对状态空间施加"动作排序 + 概率 p 排序"启发式，**深度 3 下稳定 4–5× 节点剪枝**，
单决策 < 150ms —— 因此被选为 [`decision_engine/`](decision_engine/) 的默认后端。

### 3.4 UCT-MCTS

200 次仿真的 UCT，作为对照。胜率中规中矩，**时延却是 α-β 的 8×**。

### 3.5 MCTS + 神经价值网络（`value_net.pt`）

针对 α-β 在 `p ∈ [0.25, 0.40]` 窗口的相变区表现，引入神经网络替代叶节点评估。
**该窗口防守胜率 +20pp**，代价是单决策 ≈ 1.8s。
代码：[`experiments/value_network/`](experiments/value_network/)

### 3.6 MCTS + LLM 先验（Qwen3-8B）

把 LLM 作为先验策略 π<sub>prior</sub> 注入根节点展开偏向，最终防守胜率约 28%，
但**单决策 ≈ 2.5s 远超 1s 预算**，目前仅作为研究路径而非生产默认。
代码：[`experiments/llm_prior/`](experiments/llm_prior/)

### 3.7 参数校准

将 CIC-IDS2017 / NSL-KDD 的真实告警密度反演为 `p` 初值：
[`experiments/data_calibration/`](experiments/data_calibration/) →
生成 [`experiments/data_calibration/calibration.json`](experiments/data_calibration/calibration.json)，
生产引擎启动时读取。

---

## 四、方法 — 系统落地（在线日志流）

### 4.1 架构

```
   syslog_stream.log ──▶ translator (regex / llm) ──▶ 5 维状态
                                                          │
                                                          ▼
                              decision_engine (FastAPI, α-β 默认)
                                                          │ HTTP /decide
                                                          ▼
                                controller (主循环) ──▶ dispatch
                                                          │
                                              ┌───────────┴────────────┐
                                              ▼                        ▼
                                          dry_run                  cli_subprocess
                                                                      │
                                                                      ▼
                                                                 路由器 ACL
```

### 4.2 三个模块

| 模块 | 路径 | 职责 |
|------|------|------|
| 决策引擎 | [`decision_engine/`](decision_engine/) | 接收 5 维状态，运行 α-β / MCTS，返回最优防御动作；FastAPI 暴露 `/decide` |
| 状态翻译 | [`translator/`](translator/) | 把非结构化 syslog 解析为 5 维状态；`regex`（零依赖）/ `llm`（大模型）双后端 |
| 控制枢纽 | [`controller/`](controller/) | syslog 滚动读取 → 主循环 → HTTP 调用引擎 → 命令下发（`dry_run` / `cli_subprocess`） |

### 4.3 关键设计决策（与第三章算法的对应关系）

| 设计 | 对应算法 | 原因 |
|------|----------|------|
| 默认算法 = α-β（depth=3, timeout=1s） | 3.3 | 在 ≥0.4 区间最优且时延 < 150ms |
| `DECISION_ALGORITHM=mcts` 可切 | 3.4 | 探索相变区窗口 |
| `calibration.json` 作为 `p` 初值 | 3.7 | 跨算法-生产的参数桥 |
| `regex` 翻译为默认后端 | — | 零依赖冒烟通路；`llm` 后端保留研究侧语义 |
| `dry_run` 默认下发 | — | 仿真安全；真实路由器走 `cli_subprocess` |

### 4.4 测试金字塔

```
      system_smoke_tests/test_smoke_e2e.py   ← 端到端冒烟（5 条日志 → 5 条 ACL）
                       ▲
                       │ FastAPI TestClient + 内存 syslog
                       │
   decision_engine/tests   controller/tests   translator/tests   simulation_env/tests
   ─────────────────────────────────────────────────────────────────────────────
                                  44 个单元测试，全部 < 6 秒
```

---

## 五、效果

### 5.1 算法对比（≥2,940 局主实验 + 消融）

| 算法 | 胜率（防守方，DWR） | 节点剪枝 | 单决策时延（depth=3） | 生产可用 |
|------|-------------------|---------|---------------------|---------|
| Minimax | 取决于 p | 1× | ≈ 600 ms | ✓（基线） |
| **α-β（默认）** | **p≥0.40 时最优** | **4–5×** | **≈ 150 ms** | **✓（默认）** |
| UCT-MCTS | 中等 | 1× | ≈ 1.2 s（200 仿真） | △ |
| MCTS + 神经价值网络 | p∈[0.25,0.40] 窗口 +20pp | — | ≈ 1.8 s | ◐ |
| MCTS + LLM 先验（Qwen3-8B） | 28% | — | ≈ 2.5 s | ✗（超 1s 预算） |

> 完整消融、置信区间与图表见 [`experiments/results/`](experiments/results/)。

### 5.2 系统端到端（默认路径）

```bash
$ make demo
[demo] writing sample syslog to simulation_env/syslog_stream.log...
[demo] running controller (--once) against an in-process engine...
[engine] POST /decide → block (confidence=0.61, depth=3, nodes=128)
[engine] POST /decide → isolate (confidence=0.74, depth=3, nodes=96)
[engine] POST /decide → alert (confidence=0.55, depth=3, nodes=64)
[engine] POST /decide → block (confidence=0.68, depth=3, nodes=112)
[engine] POST /decide → observe (confidence=0.50, depth=3, nodes=48)
[5/5] dispatch=dry_run    elapsed=0.71s
```

### 5.3 测试矩阵

| 测试集 | 数量 | 时间 | 状态 |
|--------|------|------|------|
| `decision_engine/tests/` | 9 | — | ✅ |
| `controller/tests/` | 8 | — | ✅ |
| `translator/tests/` | 9 | — | ✅ |
| `simulation_env/tests/` | 5 | — | ✅ |
| `system_smoke_tests/test_smoke_e2e.py` | 1 | — | ✅ |
| **合计** | **44** | **5.99 s** | **✅ 全绿** |

---

## 六、快速复现（5 个命令）

```bash
# 0) 克隆
git clone https://github.com/TFC1224/ai-hw.git && cd ai-hw

# 1) 安装（仅系统依赖；研究侧 torch/transformers 单独，见 requirements-research.txt）
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-system.txt

# 2) 跑测试（44 通过）
make test

# 3) 跑端到端冒烟（无需 Packet Tracer / 路由器 / API key）
make demo

# 4) 跑主实验（≥2,940 局，会写入 experiments/runs/）
make experiments

# 5) 跑可视化 + 复现图表
make plots
```

更多 `make` 目标见 [`Makefile`](Makefile)；详细系统文档见 [`SYSTEM_README.md`](SYSTEM_README.md)。

---

## 七、路线图

| 状态 | 项 |
|------|----|
| ✅ | 4 种搜索算法完整实现与对比 |
| ✅ | p ∈ [0.25, 0.40] 相变区系统消融 |
| ✅ | 神经价值网络 +20pp 增益 |
| ✅ | LLM 先验可行性论证 |
| ✅ | syslog → ACL 端到端冒烟（dry_run） |
| ✅ | 44 测试全绿 |
| ◐ | 真实路由器下发（`cli_subprocess` 接入 Cisco IOS / H3C Comware） |
| ◐ | 攻击侧动作空间扩展（多步杀链） |
| ◯ | 在线学习：把 `dispatch` 反馈写回 `value_net.pt` |
| ◯ | 协方差鲁棒性：`p` 漂移下的策略稳定性证明 |

---

## 八、配置速查

| 环境变量 | 默认值 | 说明 |
|----------|--------|------|
| `DECISION_ALGORITHM` | `alpha_beta` | `alpha_beta` / `mcts` / `minimax` |
| `DECISION_DEPTH` | `3` | 搜索深度 |
| `DECISION_TIMEOUT_SEC` | `1.0` | 单次决策超时 |
| `DECISION_DETECTION_PROB` | `0.23` | 检测概率初值（被请求覆盖） |
| `TRANSLATOR_BACKEND` | `regex` | `regex` / `llm` |
| `TRANSLATOR_BASE_URL` | `http://aigw.dlut.edu.cn/v1` | LLM 网关 |
| `TRANSLATOR_MODEL` | `Qwen3.5-35B-A3B` | LLM 模型 |
| `DISPATCH_BACKEND` | `dry_run` | `dry_run` / `cli_subprocess` |
| `SYSLOG_PATH` | `simulation_env/syslog_stream.log` | 待 tail 日志 |

完整列表见 [`SYSTEM_README.md`](SYSTEM_README.md)。

---

## 九、项目结构

```
ai-hw/
├── README.md                  ← 本文件
├── SYSTEM_README.md           ← 系统详细说明（架构图、配置项全表）
├── Makefile
├── requirements-system.txt    ← 系统依赖（不含 torch / transformers）
├── requirements-research.txt  ← 研究侧深度学习依赖（可选）
├── pyproject.toml
├── LICENSE                    ← MIT
├── CHANGELOG.md
│
├── experiments/               ← 第三章：算法与离线博弈
│   ├── ai_hw/                 ← IntrusionGame + 4 种搜索算法
│   ├── value_network/         ← 神经价值网络（3.5）
│   ├── llm_prior/             ← LLM 先验（3.6）
│   ├── data_calibration/      ← 参数校准（3.7）
│   └── results/               ← 主实验、统计、可视化
│
├── decision_engine/           ← 第四章：决策引擎（FastAPI）
├── translator/                ← 第四章：状态翻译（regex + llm）
├── controller/                ← 第四章：控制枢纽（主循环 + dispatch）
├── simulation_env/            ← 第四章：仿真（无需 Packet Tracer）
│
├── system_smoke_tests/        ← 第四章：端到端冒烟
├── scripts/                   ← 实验脚本 & 工具
└── data/                      ← 数据集占位（gitignore）
```

---

## 十、许可证

MIT — 见 [`LICENSE`](LICENSE)。

## 十一、引用

```bibtex
@misc{ai-hw2026,
  title  = {Game-Theoretic Search for Autonomous SOC: From Offline Game Trees to Online Syslog Streams},
  author = {TFC1224},
  year   = {2026},
  url    = {https://github.com/TFC1224/ai-hw}
}
```