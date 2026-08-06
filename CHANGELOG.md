# Changelog

## 0.1.0 — 2026-08-06

Initial public release. Includes:

- `experiments/`: 4 search algorithms (Minimax, α-β, UCT-MCTS, MCTS + neural value net, MCTS + LLM prior),
  intrusion-game model, calibration, plots.
- `decision_engine/`: FastAPI service wrapping the search algorithms.
- `translator/`: regex + LLM backends for syslog → 5-D state.
- `controller/`: tail syslog → HTTP /decide → dispatch.
- `simulation_env/`: fake syslog generator (no Packet Tracer needed).
- `system_smoke_tests/`: end-to-end smoke covering the full pipeline.
- 44 tests across unit + e2e.