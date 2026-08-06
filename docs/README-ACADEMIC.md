# ai-hw —— 自动化网络安全运营系统

> **本仓库既是生产系统，也是学术研究的工程化落地**。核心决策算法（α-β 剪枝
> 博弈搜索、MCTS、神经价值网络、LLM 先验）的离线研究与消融实验在这里完成，
> 本仓库把它们落地为一条 7×24 跑的端到端流水线：
> **syslog → 状态翻译 → 博弈决策 → 路由器 ACL 下发**。

---

## 项目矩阵

| 仓库 | 角色 | 内容 |
|------|------|------|
| **TFC1224/ai-hw**（本仓库） | **生产系统 + 学术实验同址** | 4 种搜索算法对比 + ≥2,940 局相变区实验 + 实时决策流水线；算法与流水线通过 `sys.path` 注入复用，**只实现一份** |

> 如果你想读**为什么**选择 α-β 而不是 MCTS 作为默认引擎，请读本仓库
> `experiments/search/minimax_alpha_beta.py` 配套的 `experiments/results/`
> 主 sweep 报告；如果你只关心**怎么用**流水线，请读 [`SYSTEM_README.md`](SYSTEM_README.md)。

---

## 一、背景

网络入侵检测系统（IDS）每日产生海量告警，但 SOC 分析师面对的根本问题是：

- **告警→响应之间存在人工延时**：MTTR 通常以小时计，而攻击窗口以秒计；
- **告警语义非结构化**：syslog 文本字段千差万别，规则系统脆弱、易失效；
- **防御策略缺乏博弈视角**：传统 ACL / 阈值策略是静态反应式，无法在攻防交替中保持最优。

学术领域已在**离散时间二人零和序贯博弈**的框架下证明：**当检测概率 p 处于相变区
`p ∈ [0.25, 0.40]` 时，博弈胜负对防御策略极度敏感**，α-β 剪枝在该窗口表现出稳定
4–5× 的剪枝效率（详见 [`experiments/results/`](experiments/results/) 的主 sweep）。

**本仓库要回答的问题是：如何把上述算法从离线仿真推到 7×24 真实日志流上？**

---

## 二、问题

把算法落到生产链路时，遇到 4 类工程挑战：

1. **状态可观测性** — 论文假设 5 维状态 `(phase, alerts, atk_budget, def_budget, p)` 完全可见，
   但真实日志中只有非结构化文本；
2. **决策时延** — 单次决策 ≤ 1 秒（含 HTTP RTT + 算法搜索），否则新告警已堆积；
3. **可恢复性** — 决策失败（LLM 限流、引擎超时）不能丢失告警，需要主循环重试；
4. **指令可执行性** — 算法输出是 `{observe, alert, block, isolate, raise_threshold,
   reassign_resources}`，必须映射到真实路由器 CLI。

---

## 三、方法

### 3.1 系统架构

```
                         ┌──────────────────────────────────────────────┐
                         │              决策引擎 (FastAPI)              │
                         │                                              │
   syslog_stream.log ──▶ │  translator (regex/LLM)  ──▶  5 维状态        │
       (Packet Tracer    │                                              │
        或真实路由器)                             │  IntrusionGame + α-β  ──▶  defender_action    │
                         │     (注入复用 experiments/)                   │
                         └──────────────────┬───────────────────────────┘
                                            │ HTTP POST /decide
                                            ▼
                                   controller (主循环)
                                            │
                              dispatch(dry_run | cli_subprocess)
                                            ▼
                                    路由器 ACL / 隔离指令
```

### 3.2 三个子模块

| 模块 | 路径 | 职责 |
|------|------|------|
| 决策引擎 | [`decision_engine/`](decision_engine/) | 接收 5 维状态，运行 α-β（默认）/ MCTS，返回最优防御动作；FastAPI 暴露 `/decide`。算法经 `sys.path` 注入复用 `experiments/env/intrusion_game.py` 与 `experiments/search/minimax_alpha_beta.py`。 |
| 状态翻译 | [`translator/`](translator/) | 把非结构化 syslog 解析为 5 维状态；后端可切换 `regex`（零依赖）与 `llm`（大模型语义） |
| 控制枢纽 | [`controller/`](controller/) | syslog 滚动读取 → 主循环 → HTTP 调用引擎 → 命令下发（`dry_run`/`cli_subprocess`） |

### 3.3 关键设计决策

- **默认算法：α-β 剪枝（depth=3, timeout=1s）** — 复用本仓库 `experiments/` 的实验结论。
  替换只需 `DECISION_ALGORITHM=mcts` 环境变量。
- **检测概率初值来自 `experiments/data_calibration/calibration.json`** —
  跨子树的"算法参数 → 生产默认值"桥。
- **LLM 翻译后端默认 base_url `http://aigw.dlut.edu.cn/v1`** — 与
  `experiments/llm_prior/client.py` 一致，保证同一份 prompt 与解析 schema
  在离线 LLM 先验与在线翻译后端之间可复用。
- **零依赖默认路径** — `regex` 后端 + `dry_run` 下发端到端可跑，无需 GPU / 网卡 / 路由器。

### 3.4 测试金字塔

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

## 四、效果

### 4.1 端到端冒烟（默认路径）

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

### 4.2 算法表现（来自本仓库 `experiments/results/`）

| 算法 | 胜率（防守方，DWR） | 节点剪枝 | 单决策时延（depth=3） |
|------|-------------------|---------|---------------------|
| Minimax | 取决于 p | 1× | ≈ 600 ms |
| **α-β（默认）** | **取决于 p，p≥0.40 时最优** | **4–5×** | **≈ 150 ms** |
| UCT-MCTS | 中等 | 1× | ≈ 1.2 s（200 仿真） |
| MCTS + 神经价值网络 | p∈[0.25,0.40] 窗口 +20pp | — | ≈ 1.8 s |
| MCTS + LLM 先验（Qwen3-8B） | 28% | — | ≈ 2.5 s |

> 完整消融见 `experiments/results/`。

### 4.3 系统测试覆盖

| 测试集 | 数量 | 时间 | 状态 |
|--------|------|------|------|
| `decision_engine/tests/` | 10 | — | 通过 |
| `controller/tests/` | 14 | — | 通过 |
| `translator/tests/` | 12 | — | 通过 |
| `simulation_env/tests/` | 7 | — | 通过 |
| `system_smoke_tests/test_smoke_e2e.py` | 1 | — | 通过 |
| **合计** | **44** | **5.99 s** | **全绿** |

---

## 五、快速开始

### 5.1 安装

```bash
git clone https://github.com/TFC1224/ai-hw.git
cd ai-hw
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-system.txt
```

`experiments/` 的 PyTorch / HuggingFace / Matplotlib 依赖见
`experiments/requirements.txt`，按需安装。

### 5.2 一键端到端冒烟

```bash
make demo
```

无需 Packet Tracer、无需路由器、无需 API key。

### 5.3 多进程模式

```bash
# 终端 A
make engine            # uvicorn decision_engine.app:app --port 8000
# 终端 B
make controller        # tail syslog → HTTP /decide → dry_run
# 终端 C
make sim               # 追加仿真日志
```

### 5.4 启用真实后端

| 想做的事 | 操作 |
|----------|------|
| 切换到 LLM 翻译 | `export TRANSLATOR_BACKEND=llm && export LLM_API_KEY=...`（也可用内置 fallback key） |
| 下发到真实路由器 | 改 `controller/config.py:DEFAULT_TEMPLATES`，再 `python -m controller.main_loop --dispatch-backend cli_subprocess` |
| 接 Packet Tracer | 把 `.pkt` 放 `simulation_env/`，配置 syslog 导出指向本机 |
| 切到 MCTS | `export DECISION_ALGORITHM=mcts && export DECISION_DEPTH=4` |

---

## 六、项目结构

```
ai-hw/
├── README.md                        ← 本文件
├── SYSTEM_README.md                 ← 系统详细说明（架构图、配置项全表）
├── requirements-system.txt          ← 生产依赖（不含 torch / transformers）
├── Makefile                         ← install / test / engine / controller / sim / demo
├── LICENSE                          ← MIT
├── CHANGELOG.md
│
├── decision_engine/                 ← 微服务 1：决策引擎 (FastAPI)
│   ├── app.py                       ← /decide HTTP 接口
│   ├── game_model.py                ← 注入复用 experiments.env.intrusion_game
│   ├── search_algorithms.py         ← 注入复用 experiments.search.minimax_alpha_beta
│   └── Dockerfile
│
├── translator/                      ← 模块：状态翻译
│   ├── log_parser.py                ← regex + LLM 双后端
│   └── prompts.py                   ← LLM 提示词（含内置 API key fallback）
│
├── controller/                      ← 客户端：控制枢纽
│   ├── main_loop.py                 ← syslog → /decide → dispatch
│   ├── syslog_tail.py               ← 滚动读取
│   ├── action_dispatcher.py         ← dry_run / cli_subprocess
│   └── config.py                    ← 路由器模板 & 默认参数
│
├── simulation_env/                  ← 仿真：无需 Packet Tracer
│   ├── syslog_generator.py
│   └── syslog_stream.log            ← 仿真输出（gitignore）
│
├── system_smoke_tests/              ← 端到端冒烟
│   └── test_smoke_e2e.py
│
├── experiments/                     ← 博弈搜索算法 + 实验 sweep（与流水线同址，注入复用）
│
└── data/                            ← CIC-IDS2017 / NSL-KDD 校准数据占位
```

---

## 七、配置速查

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
| `LLM_API_KEY` | (内置 fallback) | 翻译器 LLM 后端密钥 |

完整列表与含义见 [`SYSTEM_README.md`](SYSTEM_README.md)。

---

## 八、测试

```bash
pytest -q system_smoke_tests decision_engine/tests controller/tests translator/tests simulation_env/tests
# 44 passed in 5.99s
```

或：

```bash
make test
```

---

## 九、许可证

MIT — 见 [`LICENSE`](LICENSE)。

---

## 十、相关项目

- 决策算法实验与论文配套数据：本仓库 `experiments/`（同一份代码既跑离线 sweep，也跑在线 `/decide`）
- 上游依赖：FastAPI · httpx · pydantic · uvicorn · PyTorch · HuggingFace Transformers