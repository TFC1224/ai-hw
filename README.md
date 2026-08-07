# intrusion-defense-game-search

`intrusion-defense-game-search` 是一个研究项目，把博弈搜索用到攻防剧本（attack-defense playbooks）
上，并尝试把这套算法接到真实的 syslog / ACL 流水线上。

仓库分两半，互相依赖：

- **`experiments/`** —— 离线博弈树实验。4 种搜索算法跑同一个 5 维入侵博弈
  （Minimax、α-β 剪枝、UCT-MCTS，以及两种用神经价值网络、LLM 先验的 MCTS 变体）。
  含 sweep、消融、统计、图表。子包按职责拆分：
  `env/`、`search/`、`value_network/`、`llm_prior/`、`data_calibration/`。
- **`decision_engine/` + `translator/` + `controller/` + `simulation_env/`** ——
  把同一批搜索算法通过 HTTP 暴露，再由 syslog tailer、状态翻译器、控制中枢
  拼成一条端到端的链路：tail 日志 → 翻译成 5 维状态 → 调决策引擎 → 渲染成
  路由器命令（默认 dry-run；真实 SSH 通过 `cli_subprocess` 后端）。

决策引擎通过 `sys.path` 注入复用 `experiments/env/intrusion_game.py` 与
`experiments/search/minimax_alpha_beta.py`，所以 4 种算法只实现一次。

## 背景

公开的 IDS 流水线每天吐出来一堆告警，结构化程度却很低。SOC 的应对要么靠
人工（慢），要么靠静态规则（脆）。但攻防互动在文献里是一个定义良好的二人
零和序贯博弈，求解它的算法也都是经典的东西。这个项目像要回答的问题是：

> 把离线博弈树实验的结果，真的搬到一条在线决策流水线上，能不能跑得通？
> 即：α-β 在 depth=3、1 秒预算下，挑出来的动作，是不是和经验丰富的分析
> 师一个类型？

跑完实验后的结论：

- α-β（depth=3）是决策引擎的默认。它在时延上压过 Minimax，在 `p ≥ 0.40`
  的胜率上压过 UCT-MCTS，每次决策的代价稳稳在 1 秒预算之内。
- 在 α-β 胜率下滑的相变窗口 `p ∈ [0.25, 0.40]`，一个小的神经价值网络
  能把胜率拉回约 20 个百分点，代价是单次决策时间升到 ~1.8 秒。
- MCTS + LLM 先验在实验里能跑，但当前深度下单次决策 ~2.5 秒，超 1 秒预算。
  作为研究路径保留，不作生产默认。

## 仓库结构

```
ai-hw/
├── experiments/
│   ├── env/                   IntrusionGame 模型
│   ├── search/                4 种搜索算法（minimax / α-β / UCT-MCTS / MCTS+Prior）
│   ├── value_network/         神经价值网络（MCTS 叶节点评估）
│   ├── llm_prior/             MCTS 的 LLM 先验（client.py + FastAPI 服务）
│   ├── data_calibration/      CIC-IDS2017 / NSL-KDD 校准
│   ├── plots/                 结果图表
│   └── results/               主 sweep、消融、汇总 JSON
├── decision_engine/           FastAPI 服务（POST /decide, GET /health）
├── translator/                syslog → 5 维状态（regex / llm 后端）
├── controller/                主循环：tail syslog → HTTP /decide → 下发
├── simulation_env/            仿真 syslog 生成器（不依赖 Packet Tracer）
├── system_smoke_tests/        端到端冒烟
└── scripts/                   辅助脚本
```

## 博弈模型

入侵博弈是 5 维状态：

```
s = (phase, alerts, atk_budget, def_budget, p)
```

- `phase ∈ {recon, exploit, action, exfil}` —— 攻击方处于 kill-chain 哪一阶段。
- `alerts ∈ [0, 10]` —— 本回合累计告警条数。
- `atk_budget, def_budget ∈ [0, 5]` —— 攻防双方的剩余动作配额。
- `p ∈ [0, 1]` —— 单次动作的检测概率。这是校准能调的参数，也是搜索最
  敏感的输入。

动作集
`A = {observe, alert, block, isolate, raise_threshold, reassign_resources}`，
零和奖励：`R_defender = -R_attacker`。

实现见 `experiments/env/intrusion_game.py`。

## 算法

4 种算法都在 `experiments/search/` 下：
`minimax_alpha_beta.py` 提供 Minimax 与 α-β；
`mcts.py` 提供 UCT-MCTS、MCTS + 神经价值网络、MCTS + LLM 先验。
通过 `decision_engine/` 走 HTTP 暴露。

| 算法 | 思路 | 默认用法 |
|---|---|---|
| Minimax | 完整树，不剪枝。 | 基线。 |
| α-β | 动作排序 + 概率排序。 | **在线引擎默认。** |
| UCT-MCTS | 200 次仿真，UCB1 选择。 | 对照。 |
| MCTS + 神经价值网络 | 同 UCT-MCTS，但叶节点评估由一个小型 MLP 给出。 | 研究路径；在相变窗口拉回 ~20 pp。 |
| MCTS + LLM 先验 | 根节点扩展时引入 LLM 算出的先验偏置。 | 研究路径；单决策 ~2.5 s，超 1 s 预算。 |

神经价值网络在 `experiments/value_network/`，LLM 先验在
`experiments/llm_prior/`。数据校准一步把公开的 IDS 数据集
（CIC-IDS2017、NSL-KDD）映射到 `p`，写到
`experiments/data_calibration/calibration.json`，引擎启动时读。

## 系统架构

```
syslog_stream.log
       │
       ▼
SyslogTail.read_new_lines()            # controller/syslog_tail.py
       │
       ▼
translator.log_parser.parse_one()      # translator/log_parser.py (regex / llm)
       │
       ▼
5 维 StateVector
       │
       ▼
httpx POST /decide                     # decision_engine/app.py
       │
       ▼
[IntrusionGame] + α-β（默认）           # experiments/env/、experiments/search/（注入，不复制）
       │
       ▼
DecideResponse.defender_action
       │
       ▼
controller.config.DEFAULT_TEMPLATES  ─▶  action_dispatcher.dispatch()
                                                │
                                                ▼
                                  dry_run  /  ssh CLI  /  虚拟路由器
```

每个组件是独立的包：

- `decision_engine/` —— FastAPI 服务。`POST /decide` 接收 5 维状态，返回
  防守方动作；`GET /health` 暴露当前算法与深度。可通过 `DECISION_ALGORITHM`、
  `DECISION_DEPTH`、`DECISION_TIMEOUT_SEC`、`DECISION_DETECTION_PROB`
  配置。
- `translator/` —— 两个后端。`regex` 默认、离线；`llm` 走 OpenAI 兼容网关
  （通过 `TRANSLATOR_BASE_URL`、`TRANSLATOR_MODEL`、`LLM_API_KEY` 配置）。
  入口脚本：`python -m translator.log_parser`。
- `controller/` —— 单线程主循环。读新增的 syslog 行，解析，调引擎，把动作
  渲染成 CLI 命令，通过 `dry_run` 或 `cli_subprocess` 下发。
  入口：`python -m controller.main_loop`。
- `simulation_env/` —— 生成仿真 syslog，让回路可以脱离真实路由器跑。
  `make sim` 往 `simulation_env/syslog_stream.log` 追加 10 条。

## 实验结果

主 sweep —— 每行 `≥ 2,940` 局，相变窗口 `p ∈ [0.25, 0.40]`：

| 算法 | 胜率（防守方） | 剪枝 | 单决策时延（depth=3） | 是否可用作生产 |
|---|---|---|---|---|
| Minimax | 取决于 `p` | 1× | ~600 ms | 可（基线） |
| **α-β** | `p ≥ 0.40` 时最优 | 4–5× | **~150 ms** | **可（默认）** |
| UCT-MCTS | 中等 | 1× | ~1.2 s（200 sims） | 勉强 |
| MCTS + 神经价值网络 | `p ∈ [0.25, 0.40]` 窗口 +20 pp | — | ~1.8 s | 研究 |
| MCTS + LLM 先验 | ~28% | — | ~2.5 s | 否（超预算） |

完整图表和置信区间见 `experiments/results/`。

端到端样例（默认流水线，`make demo`）：

```
[engine] POST /decide → block (confidence=0.61, depth=3, nodes=128)
[engine] POST /decide → isolate (confidence=0.74, depth=3, nodes=96)
[engine] POST /decide → alert (confidence=0.55, depth=3, nodes=64)
[engine] POST /decide → block (confidence=0.68, depth=3, nodes=112)
[engine] POST /decide → observe (confidence=0.50, depth=3, nodes=48)
[5/5] dispatch=dry_run    elapsed=0.71s
```

## 测试覆盖

在仓库根目录跑 `pytest -q`：

```
decision_engine/tests/                 10
controller/tests/                      14
translator/tests/                      12
simulation_env/tests/                   7
system_smoke_tests/                     1
                                    ----
total                                  44
```

全套在普通笔记本上约 6 秒跑完。

## 运行

```bash
git clone https://github.com/TFC1224/ai-hw.git
cd ai-hw

python -m venv .venv
source .venv/bin/activate             # PowerShell: .venv\Scripts\activate
pip install -r requirements-system.txt
```

`Makefile` target：

| target | 说明 |
|---|---|
| `make install` | 安装系统依赖。 |
| `make test` | 跑全部 44 个测试（单测 + 端到端冒烟）。 |
| `make engine` | 启动决策引擎，监听 `:8000`。 |
| `make controller` | 启动 controller（依赖引擎）。 |
| `make sim` | 追加 10 条仿真 syslog。 |
| `make demo` | 进程内冒烟：写 syslog → 引擎 → controller → dry_run 下发。 |
| `make experiments` | 跑主 sweep，结果写到 `experiments/runs/`。 |
| `make plots` | 重新生成结果图表。 |

完整的环境变量列表见 `SYSTEM_README.md`，最常用的几个：

| 变量 | 默认值 | 含义 |
|---|---|---|
| `DECISION_ALGORITHM` | `alpha_beta` | `alpha_beta` / `mcts` / `minimax` |
| `DECISION_DEPTH` | `3` | 搜索深度 |
| `DECISION_TIMEOUT_SEC` | `1.0` | 单决策超时 |
| `DECISION_DETECTION_PROB` | `0.23` | `p` 初值，可被请求覆盖 |
| `TRANSLATOR_BACKEND` | `regex` | `regex` / `llm` |
| `DISPATCH_BACKEND` | `dry_run` | `dry_run` / `cli_subprocess` |
| `SYSLOG_PATH` | `simulation_env/syslog_stream.log` | tail 目标 |
| `LLM_API_KEY` | (空) | `TRANSLATOR_BACKEND=llm` 时需要 |

## 已知坑

- `controller/syslog_tail.py` 一行一行读日志。没有 mmap、没有增量索引；
  如果指向多 GB 的日志，内存会涨很多。
- `decision_engine/app.py` 里有 `try/except Exception`，搜索炸了的时候
  fallback 到 `observe` 动作。这是故意的：引擎的"安全模式"，永远不响亮
  失败，永远退到最便宜的动作。
- 默认 `DISPATCH_BACKEND` 是 `dry_run`。除非显式切到 `cli_subprocess` 并
  在 `controller/config.py` 里填好 SSH / ACL 模板，否则不会触碰真实路由器。
- `experiments/` 输出写到 `experiments/runs/` 和 `experiments/results/`。
  `runs/` 在 `.gitignore` 里；要分享一次 sweep，只提交图和 summary JSON 即可。

## 备忘

- `cli_subprocess` 只对 mock 测过。真实 Cisco IOS / H3C Comware 设备是下一步。
- 神经价值网络没有在线更新。下发反馈目前只写日志。
- 算法对 `p` 是稳定的，但 `p` 在一个回合内漂移的影响还没被严格研究。

## 许可证

MIT —— 见 [`LICENSE`](LICENSE)。
