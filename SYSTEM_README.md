# ai-MCTS 自动化防御系统

`建议.md` 的最小可行实现：在不动 `experiments/`（已有学术实验代码）的前提下，
新增四个并列的子系统，构成 **syslog → 状态翻译 → 博弈决策 → 下发指令** 的端到端
自动化闭环。

## 模块总览

| 目录 | 角色 | 启动方式 |
|------|------|----------|
| [`decision_engine/`](decision_engine/) | 微服务 1：决策引擎 (FastAPI) | `make engine` |
| [`translator/`](translator/) | 模块：状态翻译器（regex + LLM 双后端） | `python -m translator.log_parser` |
| [`controller/`](controller/) | 客户端：控制枢纽（syslog 读取 + 主循环 + 下发） | `make controller` |
| [`simulation_env/`](simulation_env/) | 仿真：样本日志 + 生成器（无需 Packet Tracer） | `make sim` |

## 系统架构

```mermaid
graph LR
    subgraph src["仿真 / 真实数据源"]
        PT[Packet Tracer<br/>test_topology.pkt] -->|syslog UDP| LOG[syslog_stream.log]
        GEN[syslog_generator.py] -->|append| LOG
    end

    subgraph ctrl["Controller"]
        TAIL[syslog_tail<br/>SyslogTail] -->|新行| PARSE[translator<br/>regex 或 LLM]
        PARSE -->|5 维状态| LOOP[main_loop]
        LOOP -->|POST /decide| ENG
        LOOP -->|rendered cmd| DISP[action_dispatcher]
    end

    subgraph eng["decision_engine"]
        API[FastAPI /decide] --> AB[alpha-beta]
        AB --> G[IntrusionGame<br/>复用 experiments]
    end

    LOG --> TAIL
    ENG -->|defender_action| LOOP
    DISP -->|ssh CLI 干跑| ROUTER[(虚拟路由器)]
```

## 三件套职责划分

```mermaid
flowchart TB
    subgraph M1["决策引擎 (decision_engine)"]
        M1a["游戏环境 IntrusionGame"]
        M1b["搜索算法 alpha-beta / MCTS"]
        M1c["FastAPI HTTP 接口"]
    end
    subgraph M2["状态翻译 (translator)"]
        M2a["regex 关键字匹配"]
        M2b["LLM 语义理解 (aigw.dlut.edu.cn)"]
        M2c["5 维状态 Schema"]
    end
    subgraph M3["控制枢纽 (controller)"]
        M3a["syslog 滚动读取"]
        M3b["编排主循环"]
        M3c["CLI 命令下发 (干跑/真实)"]
    end
    M2 --> M1
    M1 --> M3
```

## 安装

```bash
# 推荐：创建虚拟环境（与 experiments/ 共享也行）
python -m venv .venv
source .venv/bin/activate          # Linux/macOS
# .venv\Scripts\activate           # Windows PowerShell

# 仅安装新增依赖（决策引擎 + 控制器 + LLM 客户端）
pip install -r requirements-system.txt
```

> **与 experiments/requirements.txt 关系：**
> `experiments/requirements.txt`（PyTorch、HuggingFace、Matplotlib 等）保持不动，
> 本文件只新增 `fastapi/uvicorn/httpx/pydantic` 等运行时所需的轻量依赖。

## 一键端到端冒烟

```bash
make demo
```

等价于：
1. 启动 `simulation_env/syslog_generator.py` 写 5 条样本日志
2. 在同一进程内启动决策引擎（FastAPI TestClient，**无需绑定端口**）
3. 启动 controller 跑一遍主循环：每条日志翻译 → 决策 → 干跑下发
4. 在终端打印生成的 ACL 命令 + dispatch 日志

如果想看 **真实的多进程 / 多容器** 端到端，可以手动：

```bash
make engine                  # 终端 A：决策引擎
make controller              # 终端 B：控制枢纽（向 engine 发 HTTP）
make sim                     # 终端 C：仿真日志追加
```

## 单独启动各子系统

```bash
# 决策引擎
make engine                       # 后台 / 阻塞：uvicorn decision_engine.app:app

# 控制器（默认 dry_run + regex，零依赖可跑）
make controller                   # 等价于：
                                  #   python -m controller.main_loop \
                                  #     --syslog simulation_env/syslog_stream.log \
                                  #     --dispatch-backend dry_run \
                                  #     --translator-backend regex

# 仿真日志生成器
make sim                          # 追加 10 条日志到 simulation_env/syslog_stream.log
```

## 切换到真实后端

### 1. 启用 LLM 状态翻译

```bash
export LLM_API_KEY="<your key>"
export TRANSLATOR_BACKEND=llm
python -m controller.main_loop --translator-backend llm
```

参考：`translator/prompts.py`（使用的 base_url 是
`http://aigw.dlut.edu.cn/v1`，模型默认 `Qwen3.5-35B-A3B`，与 `experiments/llm_prior/client.py`
一致）。

### 2. 启用真实 CLI 下发（替代 dry_run）

修改 `controller/config.py` 中的 `DEFAULT_TEMPLATES`，填入你路由器的真实 SSH
账号、ACL 编号、接口名，然后：

```bash
python -m controller.main_loop --dispatch-backend cli_subprocess
```

### 3. 启用 Packet Tracer

把真实 `.pkt` 文件放到 `simulation_env/test_topology.pkt`，配置路由器的 syslog
导出指向 dev 机，再用：

```bash
python -m controller.main_loop --syslog /var/log/syslog
```

## 单元测试 + 端到端冒烟

```bash
pytest -q system_smoke_tests decision_engine/tests controller/tests translator/tests simulation_env/tests
```

或：

```bash
make test
```

`system_smoke_tests/test_smoke_e2e.py` 启动决策引擎（in-process）+ 5 条样本日志
+ controller 一次遍历，验证每个 syslog 行最终产生一次 ACL/隔离命令下发。

## Docker 化（决策引擎）

```bash
docker build -t decision_engine decision_engine/
docker run --rm -p 8000:8000 decision_engine
```

`controller/` 默认通过 HTTP 调用决策引擎，因此可以独立于 Docker 之外运行。
如果需要把 controller 也容器化，复制 `decision_engine/Dockerfile` 思路即可。

## 与现有项目的关系

- **不修改 `experiments/`，不复制代码。** 决策引擎通过 `sys.path`
  注入复用 `experiments.env.intrusion_game.IntrusionGame` 与
  `experiments.search.minimax_alpha_beta.alpha_beta`。
- 复用 `experiments/llm_prior/client.py` 的 LLM 调用约定
  （base_url、模型名、`LLM_API_KEY` 环境变量）。
- 共享 `experiments/data_calibration/calibration.json`（可选，
  作为 `decision_engine` 检测概率的默认值）。

## 环境变量速查

| 变量 | 默认值 | 含义 |
|------|--------|------|
| `DECISION_ALGORITHM` | `alpha_beta` | 搜索算法 |
| `DECISION_DEPTH` | `3` | 搜索深度 |
| `DECISION_TIMEOUT_SEC` | `1.0` | 单次决策超时 |
| `DECISION_DETECTION_PROB` | `0.23` | 检测概率初值（被请求覆盖） |
| `LLM_API_KEY` | (空) | 翻译器 LLM 后端密钥 |
| `TRANSLATOR_BACKEND` | `regex` | `regex` 或 `llm` |
| `TRANSLATOR_BASE_URL` | `http://aigw.dlut.edu.cn/v1` | LLM 网关 |
| `TRANSLATOR_MODEL` | `Qwen3.5-35B-A3B` | LLM 模型 |
| `DISPATCH_BACKEND` | `dry_run` | `dry_run` 或 `cli_subprocess` |
| `SYSLOG_PATH` | `simulation_env/syslog_stream.log` | 待 tail 的日志文件 |
| `SYSLOG_POLL_INTERVAL` | `2.0` | tail 轮询间隔（秒） |
| `ROUTER_HOST` / `ROUTER_USER` / `ROUTER_SSH_KEY` | 见 config.py | 下发目标路由器 |

## 端到端数据流一图流

```
syslog_file
   │
   ▼
SyslogTail.read_new_lines()           ← controller/syslog_tail.py
   │
   ▼
translator.log_parser.parse_one()     ← translator/log_parser.py (regex / LLM)
   │
   ▼
StateVector (5 维)
   │
   ▼
httpx POST /decide                    ← decision_engine/app.py
   │
   ▼
[IntrusionGame] + alpha-beta           ← experiments/*（import 而非拷贝）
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

## 进一步扩展

- **替换为真实 LLM 决策**：在 `decision_engine/game_model.py` 增加
  `algorithm="llm"` 分支，复用 `translator.prompts.py` 的提示词。
- **多路由器拓扑**：`controller/config.py.DispatchContext` 已经支持
  按请求上下文选择不同 router，只需在 `controller/main_loop._handle_one`
  中将 `DispatchContext.router` 改为来自 syslog 字段。
- **历史与审计**：把每条决策落到 SQLite（参见 `controller/LoopStats` 的扩展示例）。
- **告警降噪**：在 `translator/log_parser.py` 增加相邻时间窗内的状态聚合。
