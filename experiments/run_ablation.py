"""消融实验主入口：Minimax / α-β / MCTS / MCTS+Prior / MCTS+GPU+LLM。

支持：
- 4 种搜索方法对比
- 可选 GPU 价值网络（TorchValueNet）
- 可选 LLM 先验（需设置 LLM_API_KEY 环境变量）
- 可选校准数据环境（CalibratedGame）
- 输出 summary.json + details.jsonl

运行示例：
    # Toy 环境，Minimax vs MCTS
    python -m experiments.run_ablation --num-games 20 --depth 3 --simulations 200

    # 校准数据 + GPU 价值网络 + LLM 先验
    python -m experiments.run_ablation --num-games 20 --depth 3 --simulations 200 \\
        --calibrated --gpu --llm-prior

    # 深度消融
    for d in 2 3 4 5; do
        python -m experiments.run_ablation --num-games 20 --depth $d --simulations 200 \\
            --output experiments/runs/ablation_depth_${d}
    done
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import statistics
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from experiments.env.calibrated_game import make_calibrated_game
from experiments.env.intrusion_game import Action, IntrusionGame, State
from experiments.search.minimax_alpha_beta import SearchStats, alpha_beta, minimax
from experiments.search.mcts import MCTS
from experiments.value_network.heuristic import policy_prior as heuristic_prior


# ---------------------------------------------------------------------------
# 辅助：安全的模块导入（避免未安装时报错）
# ---------------------------------------------------------------------------

def _try_import_torch_value_net():
    try:
        from experiments.value_network.torch_value_net import TorchValueNet
        return TorchValueNet
    except Exception as e:
        print(f"[WARN] 无法加载 TorchValueNet ({e})，--gpu 模式不可用")
        return None


def _try_import_llm_prior():
    try:
        from experiments.llm_prior.client import make_policy_prior_from_llm
        return make_policy_prior_from_llm
    except Exception as e:
        print(f"[WARN] 无法加载 LLM Prior ({e})，--llm-prior 模式不可用")
        return None


# ---------------------------------------------------------------------------
# CLI 参数
# ---------------------------------------------------------------------------

def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="攻防博弈消融实验",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    # 实验控制
    parser.add_argument("--num-games",     type=int,   default=10,   help="每种方法的局数")
    parser.add_argument("--depth",        type=int,   default=2,    help="Minimax / α-β 搜索深度")
    parser.add_argument("--simulations",  type=int,   default=100,  help="MCTS 模拟次数")
    parser.add_argument("--seed",         type=int,   default=None, help="全局随机种子（默认自动生成）")
    # 输出
    parser.add_argument("--output",       type=str,   default=None, help="输出目录路径")
    parser.add_argument("--methods",       type=str,   default=None,  help="逗号分隔的方法列表，如 'minimax,alpha_beta,mcts,mcts_prior'")
    # 环境选项
    parser.add_argument("--calibrated",    action="store_true", help="使用校准数据初始化博弈环境")
    parser.add_argument("--override-prob", type=float, default=None,  help="覆盖检测概率（0~1）")
    parser.add_argument("--detection-probs", type=str, default=None,
                        help="逗号分隔的检测概率列表，如 '0.10,0.15,0.20,0.30,0.40,0.60,0.80'。"
                             "启用后将自动对每个概率值运行完整实验")
    # 增强选项
    parser.add_argument("--gpu",           action="store_true", help="MCTS+Prior 使用 GPU 价值网络")
    parser.add_argument("--llm-prior",    action="store_true", help="MCTS+Prior 使用 LLM 先验")
    parser.add_argument("--llm-model",    type=str,   default="Qwen3-8B", help="LLM 模型名称")
    return parser


# ---------------------------------------------------------------------------
# 数据类
# ---------------------------------------------------------------------------

@dataclass
class EpisodeRecord:
    method: str
    seed: int
    winner: str
    duration_sec: float
    nodes_visited: int
    nodes_pruned: int
    depth_reached: int
    cumulative_attacker_reward: float
    cumulative_defender_reward: float
    extra: Dict[str, float] = None

    def __post_init__(self):
        if self.extra is None:
            self.extra = {}


# ---------------------------------------------------------------------------
# 博弈实例工厂
# ---------------------------------------------------------------------------

def _make_game(args) -> IntrusionGame:
    if args.calibrated:
        try:
            game = make_calibrated_game(
                seed=args.seed,
                override_detection_prob=args.override_prob,
            )
            return game
        except Exception as e:
            print(f"[WARN] CalibratedGame 初始化失败，回退到默认环境: {e}")
    return IntrusionGame(
        detection_prob=args.override_prob or 0.23,
        seed=args.seed,
    )


# ---------------------------------------------------------------------------
# 先验工厂
# ---------------------------------------------------------------------------

def _make_policy_prior(args) -> Optional[Callable]:
    """根据参数构建 MCTS policy_prior 函数。"""
    if args.llm_prior:
        make_llm = _try_import_llm_prior()
        if make_llm is not None:
            print(f"[Prior] 使用 LLM Prior (model={args.llm_model})")
            return make_llm(model=args.llm_model, cache=True)

    if args.gpu:
        TorchValueNetCls = _try_import_torch_value_net()
        if TorchValueNetCls is not None:
            print("[Prior] 使用 GPU 价值网络 TorchValueNet")
            net = TorchValueNetCls.get_instance()

            def gpu_prior(state, attacker_action, defender_action) -> float:
                try:
                    base = net.evaluate(state)
                    bonus = {"block": 0.1, "isolate": 0.15, "alert": 0.05}.get(
                        defender_action.name, 0.0
                    )
                    return 1.0 / (1.0 + math.exp(-(base + bonus)))
                except Exception:
                    return 0.5

            return gpu_prior

    # 默认启发式先验
    print("[Prior] 使用启发式先验 policy_prior")
    return heuristic_prior


# ---------------------------------------------------------------------------
# 单局游戏
# ---------------------------------------------------------------------------

def _play_episode(
    method: str,
    game_template: IntrusionGame,
    seed: int,
    depth: int,
    simulations: int,
    use_order: bool,
    policy_prior_fn: Optional[Callable],
) -> EpisodeRecord:
    # 每次用独立 seed 新建游戏实例（干净、无状态共享）
    game = IntrusionGame(
        detection_prob=game_template.detection_prob,
        attack_categories=list(game_template.attack_categories),
        seed=seed,
    )
    game.reset()

    cumulative_attacker = 0.0
    cumulative_defender = 0.0
    total_nodes  = 0
    total_pruned = 0
    max_depth    = 0
    start        = time.perf_counter()
    extra: Dict[str, float] = {}

    while not game.is_terminal():
        pair: Optional[Tuple[Action, Action]] = None

        if method == "minimax":
            stats = SearchStats()
            _, pair = minimax(game, depth=depth, maximizing=True, stats=stats)
            total_nodes  += stats.nodes_visited
            total_pruned += stats.nodes_pruned
            max_depth     = max(max_depth, stats.depth_reached)

        elif method == "alpha_beta":
            stats = SearchStats()
            _, pair = alpha_beta(
                game, depth=depth, maximizing=True,
                order_actions=use_order, stats=stats
            )
            total_nodes  += stats.nodes_visited
            total_pruned += stats.nodes_pruned
            max_depth     = max(max_depth, stats.depth_reached)

        elif method in ("mcts", "mcts_prior", "mcts_gpu", "mcts_llm", "mcts_value_net"):
            mcts = MCTS(
                seed=seed,
                policy_prior=policy_prior_fn if method in ("mcts_prior", "mcts_gpu", "mcts_llm") else None,
                use_value_net=(method == "mcts_value_net"),
            )
            a, d, info = mcts.search(
                game,
                simulations=simulations,
                load_value_net=(method == "mcts_value_net"),
            )
            pair        = (a, d)
            total_nodes += info.get("nodes", 0)
            if "pruned" in info:
                total_pruned += info["pruned"]

        else:
            raise ValueError(f"unknown method: {method}")

        if pair is None:
            legal_a = game.legal_actions("attacker")
            legal_d = game.legal_actions("defender")
            pair = (random.choice(legal_a), random.choice(legal_d))

        result = game.step(*pair)
        cumulative_attacker += result.reward_attacker
        cumulative_defender += result.reward_defender

    duration = time.perf_counter() - start

    # 胜负判定（零和博弈：攻击者累计收益 > 防守者 → 攻击者赢）
    if cumulative_attacker > cumulative_defender:
        winner = "attacker"
    elif cumulative_attacker < cumulative_defender:
        winner = "defender"
    else:
        winner = "draw"

    extra["avg_detection_prob"] = game.state().detection_prob
    extra["final_phase"]        = float(game.state().phase)

    return EpisodeRecord(
        method=method,
        seed=seed,
        winner=winner,
        duration_sec=duration,
        nodes_visited=total_nodes,
        nodes_pruned=total_pruned,
        depth_reached=max_depth,
        cumulative_attacker_reward=cumulative_attacker,
        cumulative_defender_reward=cumulative_defender,
        extra=extra,
    )


# ---------------------------------------------------------------------------
# 汇总统计
# ---------------------------------------------------------------------------

def _summarize(records: List[EpisodeRecord]) -> Dict:
    summary: Dict = {}
    grouped: Dict[str, List[EpisodeRecord]] = {}
    for r in records:
        grouped.setdefault(r.method, []).append(r)

    for method, recs in grouped.items():
        n         = len(recs)
        wins      = sum(1 for r in recs if r.winner == "defender")
        losses    = sum(1 for r in recs if r.winner == "attacker")
        draws     = sum(1 for r in recs if r.winner == "draw")
        summary[method] = {
            "games":                                  n,
            "defender_wins":                         wins,
            "attacker_wins":                         losses,
            "draws":                                 draws,
            "defender_win_rate":                     wins / n,
            "attacker_win_rate":                     losses / n,
            "draw_rate":                             draws / n,
            "avg_decision_sec":                      statistics.mean(r.duration_sec for r in recs),
            "std_decision_sec":                      statistics.stdev(r.duration_sec for r in recs) if n > 1 else 0.0,
            "min_decision_sec":                      min(r.duration_sec for r in recs),
            "max_decision_sec":                      max(r.duration_sec for r in recs),
            "avg_nodes_visited":                      statistics.mean(r.nodes_visited for r in recs),
            "avg_nodes_pruned":                      statistics.mean(r.nodes_pruned for r in recs),
            "pruning_rate": (statistics.mean(r.nodes_pruned for r in recs) /
                             max(1, statistics.mean(r.nodes_visited for r in recs))),
            "avg_depth_reached":                      statistics.mean(r.depth_reached for r in recs),
            "avg_cumulative_attacker_reward":         statistics.mean(r.cumulative_attacker_reward for r in recs),
            "avg_cumulative_defender_reward":         statistics.mean(r.cumulative_defender_reward for r in recs),
            "avg_extra_detection_prob":               statistics.mean(r.extra.get("avg_detection_prob", 0) for r in recs),
            "avg_final_phase":                        statistics.mean(r.extra.get("final_phase", 0) for r in recs),
        }
    return summary


# ---------------------------------------------------------------------------
# 参数扫描模式
# ---------------------------------------------------------------------------

def _run_sweep(args, methods: List[str], probs: List[float]) -> None:
    """对多个检测概率值运行完整实验。"""
    # 每个概率值创建独立输出目录
    base_output = args.output or f"experiments/runs/sweep_{time.strftime('%Y%m%d_%H%M%S')}"
    base_dir = Path(base_output)
    base_dir.mkdir(parents=True, exist_ok=True)

    all_sweep_results: Dict[str, Dict] = {}  # {prob: summary}
    combined_records: List[EpisodeRecord] = []

    for prob in probs:
        print(f"\n{'='*70}")
        print(f"[扫描] 检测概率 p = {prob:.2f}")
        print("=" * 70)

        # 为每个概率创建独立子目录
        prob_str = f"p{prob:.2f}".replace(".", "")
        out_dir = base_dir / prob_str
        out_dir.mkdir(parents=True, exist_ok=True)

        # 创建该概率下的游戏环境
        prob_args = argparse.Namespace(
            calibrated=args.calibrated,
            override_prob=prob,
            seed=args.seed,
            gpu=args.gpu,
            llm_prior=args.llm_prior,
            llm_model=args.llm_model,
        )

        # 先验
        policy_prior_fn = None
        if "mcts_prior" in methods or "mcts_gpu" in methods or "mcts_llm" in methods:
            policy_prior_fn = _make_policy_prior(prob_args)

        game_template = _make_game(prob_args)
        game_template.reset()
        print(f"[环境] detection_prob={game_template.detection_prob:.4f}")

        # 运行该概率下的所有方法
        prob_records: List[EpisodeRecord] = []
        total_runs = len(methods) * args.num_games
        run_idx = 0

        for method in methods:
            print(f"\n[运行] 方法={method}, 局数={args.num_games}")
            for game_idx in range(args.num_games):
                run_idx += 1
                seed = 1000 * (hash(f"{prob}_{method}") % 1000) + game_idx + args.seed
                rec = _play_episode(
                    method=method,
                    game_template=game_template,
                    seed=seed,
                    depth=args.depth,
                    simulations=args.simulations,
                    use_order=True,
                    policy_prior_fn=policy_prior_fn if method in ("mcts_prior", "mcts_gpu", "mcts_llm") else None,
                )
                prob_records.append(rec)
                combined_records.append(rec)
                pct = run_idx / total_runs * 100
                print(f"  [{pct:5.1f}%] {method} 局{game_idx+1}/{args.num_games} "
                      f"→ winner={rec.winner}, "
                      f"attacker_reward={rec.cumulative_attacker_reward:.3f}")

        # 汇总该概率的结果
        prob_summary = _summarize(prob_records)
        prob_summary["_meta"] = {"detection_prob": prob, "methods": methods}

        with open(out_dir / "summary.json", "w", encoding="utf-8") as f:
            json.dump(prob_summary, f, indent=2, ensure_ascii=False)
        with open(out_dir / "details.jsonl", "w", encoding="utf-8") as f:
            for r in prob_records:
                d = asdict(r)
                d["extra"] = r.extra
                f.write(json.dumps(d, ensure_ascii=False) + "\n")

        all_sweep_results[prob_str] = prob_summary
        print(f"\n[p={prob:.2f}] 结果:")
        print(json.dumps(prob_summary, indent=2, ensure_ascii=False))

    # 保存合并的扫描结果
    with open(base_dir / "sweep_summary.json", "w", encoding="utf-8") as f:
        json.dump(all_sweep_results, f, indent=2, ensure_ascii=False)

    # 打印最终汇总表格
    print("\n" + "=" * 80)
    print("参数扫描完成 | 输出目录:", base_dir)
    print("=" * 80)
    print("\n检测概率 vs 防护方胜率 (DWR):")
    print("-" * 80)

    # 构建表格
    prob_keys = list(all_sweep_results.keys())
    print(f"{'概率':>8}", end="")
    for m in methods:
        print(f" {m:>15}", end="")
    print()
    print("-" * 80)

    for prob_key in prob_keys:
        prob_val = float(prob_key[1:]) / 100  # pXX -> 0.XX
        print(f"p={prob_val:>5.2f}", end="")
        for m in methods:
            if m in all_sweep_results[prob_key]:
                dwr = all_sweep_results[prob_key][m]["defender_win_rate"]
                print(f" {dwr:>14.1%}", end="")
            else:
                print(f" {'N/A':>15}", end="")
        print()
    print("=" * 80)


# ---------------------------------------------------------------------------
# 主函数
# ---------------------------------------------------------------------------

def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()

    # 随机种子
    if args.seed is None:
        args.seed = random.randint(0, 2**31 - 1)
    random.seed(args.seed)
    print(f"[实验] 全局种子: {args.seed}")
    print(f"[实验] 参数: depth={args.depth}, simulations={args.simulations}, "
          f"num_games={args.num_games}")

    # 方法列表
    if args.methods:
        methods = [m.strip() for m in args.methods.split(",")]
    else:
        methods = ["minimax", "alpha_beta", "mcts", "mcts_prior"]

    # 检测概率扫描模式
    if args.detection_probs:
        probs = [float(p.strip()) for p in args.detection_probs.split(",")]
        print(f"[扫描] 检测概率列表: {probs}")
        _run_sweep(args, methods, probs)
        return

    # 先验
    policy_prior_fn = None
    if "mcts_prior" in methods or "mcts_gpu" in methods or "mcts_llm" in methods:
        policy_prior_fn = _make_policy_prior(args)

    # 博弈环境
    game_template = _make_game(args)
    game_template.reset()          # 初始化 _state，避免后续 state() 断言失败
    print(f"[环境] detection_prob={game_template.detection_prob:.4f}, "
          f"attack_categories={game_template.attack_categories}")

    # 执行实验
    records: List[EpisodeRecord] = []
    total_runs = len(methods) * args.num_games
    run_idx    = 0

    for method in methods:
        print(f"\n[运行] 方法={method}, 局数={args.num_games}")
        for game_idx in range(args.num_games):
            run_idx += 1
            seed = 1000 * (hash(method) % 1000) + game_idx + args.seed
            rec  = _play_episode(
                method=method,
                game_template=game_template,
                seed=seed,
                depth=args.depth,
                simulations=args.simulations,
                use_order=True,
                policy_prior_fn=policy_prior_fn if method in ("mcts_prior", "mcts_gpu", "mcts_llm") else None,
            )
            records.append(rec)
            pct = run_idx / total_runs * 100
            print(f"  [{pct:5.1f}%] {method} 局{game_idx+1}/{args.num_games} "
                  f"→ winner={rec.winner}, "
                  f"attacker_reward={rec.cumulative_attacker_reward:.3f}, "
                  f"nodes={rec.nodes_visited}")

    # 汇总
    summary = _summarize(records)

    # 输出
    if args.output:
        out_dir = Path(args.output)
    else:
        ts      = time.strftime("%Y%m%d_%H%M%S")
        out_dir = Path("experiments/runs") / f"ablation_{ts}"
    out_dir.mkdir(parents=True, exist_ok=True)

    with open(out_dir / "summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    with open(out_dir / "details.jsonl", "w", encoding="utf-8") as f:
        for r in records:
            d = asdict(r)
            d["extra"] = r.extra
            f.write(json.dumps(d, ensure_ascii=False) + "\n")

    # 命令行打印汇总
    print("\n" + "=" * 70)
    print(f"实验完成 | 输出: {out_dir}")
    print("=" * 70)
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
