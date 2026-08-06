# Changelog

All notable changes to **ai-hw** are documented here.
This project adheres to [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-08-06 — Initial public release

### Added
- 4 种搜索算法（Minimax / α-β / UCT-MCTS / MCTS + 神经价值网络 + MCTS + LLM 先验）
- `IntrusionGame` 博弈建模与 5 维状态空间 `(phase, alerts, atk_budget, def_budget, p)`
- 主实验脚本、消融脚本、统计分析与可视化（≥2,940 局相变区实验）
- 数据校准模块（CIC-IDS2017 / NSL-KDD）→ `experiments/data_calibration/calibration.json`
- 三模块生产落地：`decision_engine/`（FastAPI 决策引擎）/`translator/`（regex + llm 翻译）/`controller/`（主循环 + dispatch）
- `simulation_env/` 仿真日志生成（无需 Packet Tracer）
- 44 个单元 + 端到端冒烟测试（5.99 s 全绿）
- 顶层 `README.md`：背景 / 问题（P1–P5）/ 算法 / 系统落地 / 效果 / 复现 / 路线图
- `SYSTEM_README.md`：系统架构、配置项全表
- `LICENSE`（MIT）、`pyproject.toml`、完整 `.gitignore`