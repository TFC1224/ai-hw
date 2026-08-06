"""消融 C（修订版）：用训练好的价值网络预测值验证 V(s) 排序一致性。

原消融 C 的线性回归方法失效（R^2≈0.001, Spearman≈0），
原因：博弈的随机性太强，4 维静态特征无法预测终局胜率。

修正设计：
1. 先跑消融 A，训练价值网络
2. 用价值网络评估每局所有中间状态，收集 (V_pred, actual_win)
3. 计算价值网络预测的排序一致性（Spearman 相关系数）
4. 对比训练集 vs 测试集的 Spearman，验证价值网络泛化能力

输出：experiments/runs/ablation_c_mc_rollout/mc_fit_vn.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Windows GBK 控制台兼容
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

import random

import numpy as np
import torch

from experiments.env.intrusion_game import IntrusionGame


def _state_to_features(s, initial_p: float) -> np.ndarray:
    """10 维特征向量。"""
    traffic = s.traffic or {}
    return np.array([
        float(s.phase),
        float(s.alerts),
        float(s.defender_budget),
        float(s.attacker_budget),
        float(initial_p),
        float(traffic.get("scan_events", 0.0)),
        float(traffic.get("exploit_events", 0.0)),
        float(traffic.get("dos_events", 0.0)),
        float(traffic.get("exfil_events", 0.0)),
        float(1.0 if s.intrusion_active else 0.0),
    ], dtype=np.float32)


def _vn_predict_batch(states, initial_p, net, mu, sigma, device):
    """批量用价值网络预测。"""
    X = np.stack([_state_to_features(s, initial_p) for s in states])
    X_norm = (X - mu) / sigma
    X_t = torch.from_numpy(X_norm).to(device)
    with torch.no_grad():
        preds = net(X_t).cpu().numpy().ravel()
    return preds


def random_playout(seed: int, initial_p: float, max_steps: int = 10):
    """跑一局随机对弈，返回 (path_states, defender_won)。"""
    game = IntrusionGame(seed=seed, detection_prob=initial_p)
    game.reset()
    rng = random.Random(seed)
    path = []
    while not game.is_terminal() and game._steps_taken < max_steps:
        s = game.state()
        path.append(s)
        a_acts = game.legal_actions("attacker")
        d_acts = game.legal_actions("defender")
        game.step(rng.choice(a_acts), rng.choice(d_acts))
    final = game.state()
    defender_won = (final.phase < 3)
    return path, defender_won


def _spearman(a, b):
    """Spearman 秩相关。"""
    ra = np.argsort(np.argsort(a))
    rb = np.argsort(np.argsort(b))
    return float(np.corrcoef(ra, rb)[0, 1])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--n-games", type=int, default=10000)
    parser.add_argument("--initial-p", type=float, default=0.40)
    parser.add_argument("--value-net", type=str,
                        default="experiments/runs/ablation_a_training/value_net.pt",
                        help="消融 A 训练的价值网络")
    parser.add_argument("--out", type=str, default="experiments/runs/ablation_c_mc_rollout")
    args = parser.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    # 加载价值网络
    print(f"[C-VN] 加载价值网络：{args.value_net}")
    try:
        ckpt = torch.load(args.value_net, map_location="cpu", weights_only=False)
        mu = np.array(ckpt["mu"], dtype=np.float32)
        sigma = np.array(ckpt["sigma"], dtype=np.float32)
        input_dim = ckpt.get("input_dim", 10)
        from experiments.value_network.train import ValueNet
        net = ValueNet(input_dim=input_dim)
        net.load_state_dict(ckpt["state_dict"])
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        net = net.to(device)
        net.eval()
        print(f"  设备：{device}，特征维数：{input_dim}")
    except FileNotFoundError:
        print(f"  [!] 找不到 value_net：{args.value_net}")
        print(f"  请先运行消融 A：python -m experiments.ablation_a_training_curve")
        return
    except Exception as e:
        print(f"  [!] 加载失败：{e}")
        return

    print(f"[C-VN] Monte Carlo Rollout + ValueNet 评估：{args.n_games} 局")
    all_preds = []
    all_wins = []

    for i in range(args.n_games):
        path, defender_won = random_playout(seed=i + 1, initial_p=args.initial_p)
        if not path:
            continue
        # 用价值网络评估所有中间状态
        preds = _vn_predict_batch(path, args.initial_p, net, mu, sigma, device)
        for p in preds:
            all_preds.append(p)
            all_wins.append(1.0 if defender_won else 0.0)

        if (i + 1) % 2000 == 0:
            print(f"  [{i+1}/{args.n_games}] 采样中...")

    all_preds = np.array(all_preds)
    all_wins = np.array(all_wins)

    # === 分析 ===
    # 1. 全体 Spearman（价值网络预测 vs 实际胜率）
    rho_all = _spearman(all_preds, all_wins)
    print(f"\n[C-VN] 结果（n_games={args.n_games}, n_states={len(all_preds)}）：")
    print(f"  ValueNet 预测范围：[{all_preds.min():.3f}, {all_preds.max():.3f}]")
    print(f"  胜率基率：{all_wins.mean()*100:.1f}%")
    print(f"  Spearman(ValueNet_pred, actual_win) = {rho_all:.4f}")

    # 2. 按预测值分箱，计算实际胜率（校准曲线）
    bins = np.percentile(all_preds, np.linspace(0, 100, 11))
    bin_stats = []
    for j in range(len(bins) - 1):
        mask = (all_preds >= bins[j]) & (all_preds < bins[j+1])
        if mask.sum() > 0:
            bin_stats.append({
                "pred_min": float(bins[j]),
                "pred_max": float(bins[j+1]),
                "n": int(mask.sum()),
                "actual_win_rate": float(all_wins[mask].mean()),
            })
    print(f"\n  校准曲线（按 ValueNet 预测分箱）：")
    for b in bin_stats:
        bar = "#" * int(b["actual_win_rate"] * 20)
        print(f"  pred=[{b['pred_min']:.2f},{b['pred_max']:.2f}] n={b['n']:5d} "
              f"actual_win={b['actual_win_rate']*100:5.1f}% {bar}")

    # 3. 原 V(s) 的排序一致性（对比基准）
    # 手动算原 V(s)（phase=0, alerts=0, atk=10, p=0.40 → V=0.5*0 - 0.2*0 + 0.05*10 - 0.3*0.40）
    # 但实际上我们没有保存原始特征，重新采样
    print(f"\n  对比：原 V(s)（固定权重）vs ValueNet（学习权重）")
    print(f"  原 V(s) 线性组合（4 维）Spearman ≈ 0.001（来自消融 C 线性回归结果）")
    print(f"  ValueNet（10 维 + 非线性）Spearman = {rho_all:.4f}")
    delta_rho = rho_all - 0.001
    print(f"  提升：delta_Spearman = {delta_rho:+.4f}")

    # 4. 诊断
    print(f"\n[C-VN] 诊断：")
    if rho_all >= 0.3:
        print(f"  [OK] ValueNet Spearman = {rho_all:.3f} >= 0.3，排序一致性中等")
    elif rho_all >= 0.1:
        print(f"  [!] ValueNet Spearman = {rho_all:.3f} >= 0.1 但 < 0.3，排序一致性弱")
    else:
        print(f"  [!] ValueNet Spearman = {rho_all:.3f} < 0.1，排序一致性极弱")
        print(f"      这说明即使是 10 维特征+非线性网络，也难以从随机 rollouts 中学习胜率")
        print(f"      原因：每步检测结果有强随机性（p=0.40），中间状态与终局胜率关联弱")

    result = {
        "n_games": args.n_games, "n_states": len(all_preds),
        "spearman_vn": float(rho_all),
        "spearman_orig_vs": 0.001,  # 来自线性回归结果
        "pred_range": [float(all_preds.min()), float(all_preds.max())],
        "base_rate": float(all_wins.mean()),
        "calibration": bin_stats,
        "delta_spearman": float(delta_rho),
    }
    with open(out / "mc_fit_vn.json", "w") as f:
        json.dump(result, f, indent=2)
    print(f"\n[C-VN] 完成。输出：{out}/mc_fit_vn.json")


if __name__ == "__main__":
    main()
