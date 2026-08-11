# ai-MCTS 自动化防御系统

`decision_engine/` / `translator/` / `controller/` / `simulation_env/` 这四个新模块，
是把 `experiments/` 里已经做好的算法接到 syslog 上跑端到端用的。

不动 `experiments/`，不复制算法代码 —— 决策引擎通过 `sys.path` 注入复用
`experiments.env.intrusion_game.IntrusionGame` 和 `experiments.search.minimax_alpha_beta.alpha_beta`。
LLM 翻译复用 `experiments/llm_prior/client.py` 的调用约定（base_url、模型名、环境变量）。
检测概率初值可选地读 `experiments/data_calibration/calibration.json`（默认 `p=0.145`，来自 CIC-IDS2017 校准；2026-08-10 A.2 修复后 decision_engine 与 translator 一致）。

> **算法推荐（2026-08-11 sweep 结论）**：`p < 0.50` 时首选 **UCT-MCTS (sims=200)**，
> `p ≥ 0.50` 时 α-β 与 MCTS 收敛到相近胜率。完整数据见
> [`log/2026-08-11-complete-experiment-log.md`](../log/2026-08-11-complete-experiment-log.md) 和
> [README §结论](../README.md#结论)。

## 模块

| 目录 | 角色 | 启动 |
|---|---|---|
| `decision_engine/` | FastAPI 服务，POST /decide | `make engine` |
| `translator/` | syslog → 5 维状态（regex / llm） | `python -m translator.log_parser` |
| `controller/` | 主循环 + 下发（dry_run / cli_subprocess） | `make controller` |
| `simulation_env/` | 仿真日志生成器，不需要 Packet Tracer | `make sim` |

## 架构

```
syslog_stream.log ──▶ SyslogTail ──▶ translator (regex/llm) ──▶ 5 维状态
                                                                      │
                                                                      ▼
                                              POST /decide → decision_engine
                                                                      │
                                                                      ▼
                                            controller ← DecideResponse.defender_action
                                                                      │
                                                                      ▼
                                                  action_dispatcher (dry_run / ssh)
                                                                      │
                                                                      ▼
                                                                  路由器
```

## 安装

```bash
python -m venv .venv
source .venv/bin/activate           # PowerShell: .venv\Scripts\activate
pip install -r requirements-system.txt
```

`requirements-system.txt` 只加 `fastapi / uvicorn / httpx / pydantic` 等运行时依赖。
`experiments/requirements.txt` 里的 PyTorch / HuggingFace / Matplotlib 不动。

## 一键冒烟

```bash
make demo
```

这个 target 会：写 5 条样本日志 → in-process 起决策引擎（FastAPI TestClient，不绑端口）→
controller 跑一遍主循环 → 终端打印生成的 ACL 命令。

要分进程跑：

```bash
make engine        # 终端 A
make controller    # 终端 B（向 engine 发 HTTP）
make sim           # 终端 C
```

## 切换真实后端

### LLM 翻译

```bash
export LLM_API_KEY="<key>"
export TRANSLATOR_BACKEND=llm
python -m controller.main_loop --translator-backend llm
```

base_url 和模型默认在 `translator/prompts.py`，跟 `experiments/llm_prior/client.py` 一致。

### 真实路由器下发

改 `controller/config.py` 里的 `DEFAULT_TEMPLATES`（填 SSH 账号、ACL 编号、接口名），然后：

```bash
python -m controller.main_loop --dispatch-backend cli_subprocess
```

### Packet Tracer

把 `.pkt` 放 `simulation_env/test_topology.pkt`，路由器 syslog 导出指向本机，再用：

```bash
python -m controller.main_loop --syslog /var/log/syslog
```

## 测试

```bash
make test
# 或者
pytest -q system_smoke_tests decision_engine/tests controller/tests translator/tests simulation_env/tests
```

`system_smoke_tests/test_smoke_e2e.py` 是端到端：in-process 引擎 + 5 条样本日志 + controller 一次遍历，验证每个 syslog 行最终产生一次下发。

## Docker

```bash
docker build -t decision_engine decision_engine/
docker run --rm -p 8000:8000 decision_engine
```

controller 默认走 HTTP，调 engine 就行，跟 Docker 解耦。controller 自己要容器化的话，照着 `decision_engine/Dockerfile` 抄一份。

## 环境变量

| 变量 | 默认 | 含义 |
|---|---|---|
| `DECISION_ALGORITHM` | `alpha_beta` | 搜索算法（默认 `alpha_beta`，推荐 `p < 0.50` 时改 `mcts`） |
| `DECISION_DEPTH` | `3` | 搜索深度 |
| `DECISION_TIMEOUT_SEC` | `1.0` | 单次决策超时 |
| `DECISION_DETECTION_PROB` | `0.145` | 检测概率初值（2026-08-10 A.2 修复后从 calibration.json 读取），被请求覆盖 |
| `DECISION_POLICY_PRIOR` | `none` | `none` / `heuristic` / `llm`（2026-08-10 B.1 接入） |
| `DECISION_VALUE_NET` | `none` | `none` / `linear` / `torch`（2026-08-10 B.1 接入，**注意** Phase 2 实测为 negative transfer） |
| `LLM_API_KEY` | (空) | 翻译器 LLM 密钥 |
| `TRANSLATOR_BACKEND` | `regex` | `regex` / `llm` |
| `TRANSLATOR_BASE_URL` | `http://aigw.dlut.edu.cn/v1` | LLM 网关 |
| `TRANSLATOR_MODEL` | `Qwen3.5-35B-A3B` | LLM 模型 |
| `DISPATCH_BACKEND` | `dry_run` | `dry_run` / `cli_subprocess` |
| `SYSLOG_PATH` | `simulation_env/syslog_stream.log` | 待 tail 日志 |
| `SYSLOG_POLL_INTERVAL` | `2.0` | tail 轮询秒数 |
| `ROUTER_HOST` / `ROUTER_USER` / `ROUTER_SSH_KEY` | 见 `config.py` | 下发目标 |

## 数据流

```
syslog_file
   │
   ▼
SyslogTail.read_new_lines()            # controller/syslog_tail.py
   │
   ▼
translator.log_parser.parse_one()      # translator/log_parser.py
   │
   ▼
StateVector (5 维)
   │
   ▼
httpx POST /decide                     # decision_engine/app.py
   │
   ▼
[IntrusionGame] + alpha-beta            # experiments/*（import，不拷贝）
   │
   ▼
DecideResponse.defender_action
   │
   ▼
controller.config.DEFAULT_TEMPLATES 渲染 → action_dispatcher.dispatch()
   │
   ▼
ssh CLI / 干跑日志
```

## 可以扩展的方向（自己备忘）

- `decision_engine/game_model.py` 加 `algorithm="llm"` 分支，复用 `translator.prompts.py` 的提示词，让 LLM 直接出动作。
- `controller/config.py.DispatchContext` 已经支持按上下文选 router，把 `DispatchContext.router` 改成来自 syslog 字段就能多路由器。
- 决策落 SQLite 做审计：参考 `controller/LoopStats` 的扩展示例。
- `translator/log_parser.py` 加相邻时间窗聚合，做告警降噪。
- **LLM cache 精度提升**：把 budgets 网格从 1/5/10 三档扩展为 0–10 整数 11 档（预计 ~6.5 h API 时间；2026-08-11 Phase 4 局限）。
- **AlphaZero 自对弈训练**：替代监督预训练价值网（监督目标 vs 博弈评估目标不兼容，Phase 2 实证）。