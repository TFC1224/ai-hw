# ai-hw

仓库包含两部分东西，互相依赖：

1. `experiments/` — 离线的攻防博弈实验：4 种搜索算法（Minimax / α-β / UCT-MCTS / MCTS + 神经价值网络 / MCTS + LLM 先验），主实验、统计、可视化。
2. `decision_engine/` + `translator/` + `controller/` + `simulation_env/` — 把上面的算法嵌到 syslog → 路由 ACL 的端到端管线里，跑 FastAPI + 控制循环 + 命令下发。

`decision_engine/` 通过 `sys.path` 注入复用 `experiments/ai_hw/` 的算法，所以只有一份实现。

## 仓库结构

```
ai-hw/
├── experiments/
│   ├── ai_hw/                  IntrusionGame 模型 + 搜索算法
│   ├── value_network/          神经价值网络
│   ├── llm_prior/              LLM 先验
│   ├── data_calibration/       CIC-IDS2017 / NSL-KDD 校准
│   └── results/                主实验、统计、可视化脚本
├── decision_engine/            FastAPI 服务（POST /decide、GET /health）
├── translator/                 syslog → 5 维状态（regex / llm 后端）
├── controller/                 主循环：tail syslog → HTTP /decide → dispatch
├── simulation_env/             不需要 Packet Tracer 的仿真
├── system_smoke_tests/         端到端冒烟
└── scripts/                    一些工具脚本
```

## 跑起来

```bash
pip install -r requirements-system.txt
make test     # 单元测试
make demo     # 端到端冒烟，不需要路由器 / API key
```

`make` 目标：

| target | 干啥 |
|---|---|
| `install` | 安装系统依赖 |
| `test` | 跑 44 个单元 + 冒烟测试 |
| `engine` | 启动决策引擎 (uvicorn :8000) |
| `controller` | 启动控制循环（要 engine 在跑） |
| `sim` | 启动仿真日志生成器 |
| `demo` | 写一段 syslog，用 in-process 引擎跑一遍 dry_run |
| `experiments` | 跑主实验，会写 `experiments/runs/` |
| `plots` | 重新生成结果图表 |

## 关键事实

- 默认算法是 α-β（depth=3, timeout=1s）。其他算法通过 `DECISION_ALGORITHM=mcts` / `minimax` 切换。
- `controller/` 默认 `DISPATCH_BACKEND=dry_run`，不会动真路由器；接真机改 `cli_subprocess`。
- `translator/` 默认 `TRANSLATOR_BACKEND=regex`，零依赖；要语义更准就 `llm`，需要 `LLM_API_KEY`。
- `experiments/data_calibration/calibration.json` 给出 `p` 初值，启动时被引擎读入。
- 测试矩阵是 9 + 8 + 9 + 5 + 1 = 32 个单测 + 1 个 e2e，共 **44 个**，按 `pytest -q` 输出。本地时间在 ~6s 左右。

## 算法对比

数据来自 `experiments/results/`，每行跑 ≥2,940 局相变区：

| 算法 | 节点剪枝 | depth=3 单决策时延 | 备注 |
|---|---|---|---|
| Minimax | 1× | ~600 ms | 基线 |
| α-β | 4–5× | ~150 ms | 默认；p ≥ 0.40 时胜率最高 |
| UCT-MCTS | — | ~1.2 s（200 仿真） | 胜率一般 |
| MCTS + 神经价值网络 | — | ~1.8 s | p ∈ [0.25, 0.40] 窗口胜率 +20pp |
| MCTS + LLM 先验 (Qwen3-8B) | — | ~2.5 s | 实验目的，超 1s 预算 |

## 配置文件 / 环境变量

完整列表在 `SYSTEM_README.md`，常用的几个：

| 变量 | 默认 | 说明 |
|---|---|---|
| `DECISION_ALGORITHM` | `alpha_beta` | `alpha_beta` / `mcts` / `minimax` |
| `DECISION_DEPTH` | `3` | 搜索深度 |
| `DECISION_TIMEOUT_SEC` | `1.0` | 单次决策超时 |
| `DECISION_DETECTION_PROB` | `0.23` | 检测概率初值，被请求覆盖 |
| `TRANSLATOR_BACKEND` | `regex` | `regex` / `llm` |
| `DISPATCH_BACKEND` | `dry_run` | `dry_run` / `cli_subprocess` |
| `SYSLOG_PATH` | `simulation_env/syslog_stream.log` |  |
| `LLM_API_KEY` | (内置 fallback) | |

## 已知坑

- `controller/main_loop.py` 默认按行读 syslog，超大文件没有 mmap，>1 GB 自己换 `syslog_tail.py` 里的实现。
- `decision_engine/app.py` 里 `try/except Exception` 是故意保留的兜底，任何决策异常都会回退 `observe` 动作。这是产品决定，不是 bug。
- `experiments/` 里部分脚本（`main_experiment.py` 之类）会写 `experiments/runs/`，这目录已经在 `.gitignore` 里。
- `tests/` 一共 33 个，加上 e2e 是 44。如果再加测试请同步更新本 README 的数字（不然又对不上）。

## TODO（自己记一下）

- 真实路由器下发 (`cli_subprocess`) 还没在真机上跑过，目前只做了 mock。
- `value_net.pt` 没接在线学习，dispatch 反馈没回写。
- `p` 漂移下的策略稳定性，没做严格的协方差分析。

## License

MIT — 见 [`LICENSE`](LICENSE)。