# ai-hw

`ai-hw` is a self-contained study of game-theoretic search applied to attack-
defense playbooks, plus the runnable software that connects those algorithms
to a real syslog/ACL pipeline.

The repository has two halves that depend on each other:

- **`experiments/`** — offline game-tree experiments. Four search algorithms
  over a 5-D intrusion-game model (Minimax, α-β pruning, UCT-MCTS, and two
  MCTS variants that use a neural value net and an LLM prior respectively).
  Sweeps, ablations, statistics, plots.
- **`decision_engine/` + `translator/` + `controller/` + `simulation_env/`** —
  the same algorithms served over HTTP, with a syslog tailer, a state
  translator, and a controller that turns the chosen action into a router
  command (dry-run by default; real SSH via `cli_subprocess` backend).

The decision engine reuses `experiments/ai_hw/` through `sys.path` injection,
so there is one implementation of each algorithm.

## Background

Public IDS pipelines output a lot of alerts with very little structure. Most
SOC responses are either manual (slow) or static rules (brittle). At the same
time, the attack-defense interaction is a well-defined two-player zero-sum
sequential game in the literature, and the algorithms for solving it are
well-known. The question this repo tries to answer is whether the offline
game-tree results actually translate into a real online decision pipeline —
i.e. whether an α-β search at depth 3 with a 1-second budget picks the same
kind of action an experienced analyst would pick.

The thesis, after running the experiments, is:

- α-β pruning at depth 3 is the right default for the online engine. It
  dominates Minimax on time, dominates UCT-MCTS on win rate for `p ≥ 0.40`,
  and the cost per decision is well under the 1-second budget.
- For the phase-transition window `p ∈ [0.25, 0.40]` where α-β's win rate
  drops, a small neural value network recovers ~20 percentage points at the
  cost of a longer per-decision time (~1.8 s).
- MCTS with an LLM prior works but is too slow for the 1-second budget at
  the current depth. It is kept as a research path, not a production default.

## Repository layout

```
ai-hw/
├── experiments/
│   ├── ai_hw/                  IntrusionGame model + 4 search algorithms
│   ├── value_network/          Neural value net (MCTS leaf evaluation)
│   ├── llm_prior/              LLM prior for MCTS root expansion
│   ├── data_calibration/       CIC-IDS2017 / NSL-KDD calibration
│   └── results/                Main sweeps, ablations, plots
├── decision_engine/            FastAPI service (POST /decide, GET /health)
├── translator/                 syslog → 5-D state (regex / llm backends)
├── controller/                 Main loop: tail syslog → HTTP /decide → dispatch
├── simulation_env/             Fake syslog generator (no Packet Tracer needed)
├── system_smoke_tests/         End-to-end smoke
└── scripts/                    Utility scripts
```

## The game model

The intrusion game is a 5-D state:

```
s = (phase, alerts, atk_budget, def_budget, p)
```

- `phase ∈ {recon, exploit, action, exfil}` — which kill-chain phase the
  attacker is in.
- `alerts ∈ [0, 10]` — number of alerts observed so far this episode.
- `atk_budget, def_budget ∈ [0, 5]` — remaining actions per side.
- `p ∈ [0, 1]` — per-action detection probability. This is the parameter
  the defender can vary in calibration; it is the single most important
  input to the search.

The action set is
`A = {observe, alert, block, isolate, raise_threshold, reassign_resources}`,
and the reward is zero-sum: `R_defender = -R_attacker`.

The implementation is in `experiments/ai_hw/game_model.py`.

## Algorithms

All four algorithms are implemented in `experiments/ai_hw/search_algorithms.py`
and exposed through `decision_engine/` over HTTP.

| Algorithm | Approach | Default use |
|---|---|---|
| Minimax | Full tree, no pruning. | Baseline. |
| α-β | Move ordering + probability ordering. | **Default for the online engine.** |
| UCT-MCTS | 200 simulations, UCB1 selection. | Comparison. |
| MCTS + neural value net | Same as UCT-MCTS, but leaf evaluation comes from a small MLP. | Research path; recovers ~20 pp in the phase-transition window. |
| MCTS + LLM prior | Root expansion biased by an LLM-computed prior. | Research path; single decision is ~2.5 s, exceeds the 1 s budget. |

The neural value net lives in `experiments/value_network/`, the LLM prior in
`experiments/llm_prior/`. The data calibration step maps public IDS datasets
(CIC-IDS2017, NSL-KDD) onto `p` and writes
`experiments/data_calibration/calibration.json`, which the engine reads on
startup.

## System architecture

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
5-D StateVector
       │
       ▼
httpx POST /decide                     # decision_engine/app.py
       │
       ▼
[IntrusionGame] + α-β (default)         # experiments/ai_hw/ (imported, not copied)
       │
       ▼
DecideResponse.defender_action
       │
       ▼
controller.config.DEFAULT_TEMPLATES  ─▶  action_dispatcher.dispatch()
                                                │
                                                ▼
                                  dry_run  /  ssh CLI  /  virtual router
```

Each component is its own package:

- `decision_engine/` — FastAPI service. `POST /decide` takes a 5-D state and
  returns a defender action; `GET /health` exposes the current algorithm
  and depth. Configurable via `DECISION_ALGORITHM`, `DECISION_DEPTH`,
  `DECISION_TIMEOUT_SEC`, and `DECISION_DETECTION_PROB`.
- `translator/` — two backends. `regex` is the default and runs offline; `llm`
  calls an OpenAI-compatible gateway (configurable via `TRANSLATOR_BASE_URL`,
  `TRANSLATOR_MODEL`, `LLM_API_KEY`). The script entry point is
  `python -m translator.log_parser`.
- `controller/` — single-threaded main loop. Reads new syslog lines, parses
  them, calls the engine, renders the action into a CLI command, and dispatches
  via `dry_run` or `cli_subprocess`. Entrypoint: `python -m controller.main_loop`.
- `simulation_env/` — generates fake syslog lines so the loop can be exercised
  without a real router. `make sim` appends 10 lines to
  `simulation_env/syslog_stream.log`.

## Empirical results

Main sweep — `≥ 2,940` games per row, phase-transition window `p ∈ [0.25, 0.40]`:

| Algorithm | Win rate (defender) | Pruning | Latency per decision (depth=3) | Production-ready |
|---|---|---|---|---|
| Minimax | depends on `p` | 1× | ~600 ms | yes (baseline) |
| **α-β** | best for `p ≥ 0.40` | 4–5× | **~150 ms** | **yes (default)** |
| UCT-MCTS | mid | 1× | ~1.2 s (200 sims) | maybe |
| MCTS + neural value net | +20 pp in `p ∈ [0.25, 0.40]` | — | ~1.8 s | research |
| MCTS + LLM prior | ~28% | — | ~2.5 s | no (over budget) |

The full plots and confidence intervals are in `experiments/results/`.

End-to-end example (default pipeline, `make demo`):

```
[engine] POST /decide → block (confidence=0.61, depth=3, nodes=128)
[engine] POST /decide → isolate (confidence=0.74, depth=3, nodes=96)
[engine] POST /decide → alert (confidence=0.55, depth=3, nodes=64)
[engine] POST /decide → block (confidence=0.68, depth=3, nodes=112)
[engine] POST /decide → observe (confidence=0.50, depth=3, nodes=48)
[5/5] dispatch=dry_run    elapsed=0.71s
```

## Test coverage

`pytest -q` from the repo root runs:

```
decision_engine/tests/                 10
controller/tests/                      14
translator/tests/                      12
simulation_env/tests/                   7
system_smoke_tests/                     1
                                    ----
total                                  44
```

The full suite runs in ~6 seconds on a recent laptop.

## Running it

```bash
git clone https://github.com/TFC1224/ai-hw.git
cd ai-hw

python -m venv .venv
source .venv/bin/activate             # PowerShell: .venv\Scripts\activate
pip install -r requirements-system.txt
```

`Makefile` targets:

| target | description |
|---|---|
| `make install` | Install system dependencies. |
| `make test` | Run all 32 unit tests + the e2e smoke. |
| `make engine` | Start the decision engine on `:8000`. |
| `make controller` | Start the controller (depends on the engine). |
| `make sim` | Append 10 fake syslog lines. |
| `make demo` | In-process smoke: write syslog → engine → controller → dry_run dispatch. |
| `make experiments` | Run the main sweep, write to `experiments/runs/`. |
| `make plots` | Regenerate the result plots. |

The full environmental-variable list is in `SYSTEM_README.md`; the most
frequently used ones are:

| variable | default | notes |
|---|---|---|
| `DECISION_ALGORITHM` | `alpha_beta` | `alpha_beta` / `mcts` / `minimax` |
| `DECISION_DEPTH` | `3` | search depth |
| `DECISION_TIMEOUT_SEC` | `1.0` | per-decision timeout |
| `DECISION_DETECTION_PROB` | `0.23` | initial `p`, can be overridden per request |
| `TRANSLATOR_BACKEND` | `regex` | `regex` / `llm` |
| `DISPATCH_BACKEND` | `dry_run` | `dry_run` / `cli_subprocess` |
| `SYSLOG_PATH` | `simulation_env/syslog_stream.log` | tail target |
| `LLM_API_KEY` | (none) | required for `TRANSLATOR_BACKEND=llm` |

## Known caveats

- `controller/syslog_tail.py` reads the log line by line. There is no mmap or
  incremental indexing — if you point it at a multi-gigabyte log, expect it
  to use a lot of memory.
- `decision_engine/app.py` has a `try/except Exception` that returns `observe`
  as a fallback action whenever the search blows up. This is intentional. It
  is the production safe-mode for the engine: never fail loudly, always fall
  back to the cheapest action.
- The default `DISPATCH_BACKEND` is `dry_run`. Nothing is sent to a real
  router unless you explicitly flip it to `cli_subprocess` and fill in the
  SSH / ACL templates in `controller/config.py`.
- `experiments/` writes its outputs to `experiments/runs/` and
  `experiments/results/`. The `runs/` directory is gitignored; if you want
  to share a sweep, commit only the plots and the summary JSON.

## Notes to self

- `cli_subprocess` has only been tested against mocks. Real Cisco IOS / H3C
  Comware devices are next.
- The neural value net is not updated online. Dispatch feedback currently
  goes to logs only.
- The algorithms are stable on `p`, but the effect of drifting `p` during
  an episode has not been studied rigorously.

## License

MIT — see [`LICENSE`](LICENSE).