"""实验可复现入口说明。

各子目录职责：

- `env/`：攻防博弈环境与状态编码，无外部依赖。
- `search/`：极小极大、α-β、MCTS 与带先验的 MCTS。
- `value_network/`：轻量价值网络（含离线训练入口与启发式评估）。
- `baselines/`：随机策略、贪婪防守者基线（后续加入）。
- `run_*.py`：各实验主入口，输出到 `experiments/runs/<实验名>/<时间戳>/`。

运行示例：

```bash
python -m experiments.run_ablation --depth 3 --simulations 200
```
"""

