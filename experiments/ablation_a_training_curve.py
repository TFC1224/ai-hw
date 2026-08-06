"""消融 A：价值网络训练曲线与测试集泛化误差采集。

目的：检验 §7.2.3 "假设 B（价值网络过拟合）"——
如果训练 loss 持续下降而测试集 loss 上升，则过拟合成立。

关键设计修正（基于 IntrusionGame 真实接口）：
- IntrusionGame 必须先 reset() 才能 step()/state()
- detection_prob 不是常量（block/alert/reassign 都会修改），需锁定初始 p
- reward 不在 state 上，需逐局累积
- 攻方赢的判定 = phase == num_phases-1（攻击者到达最终阶段）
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

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from torch.utils.data import DataLoader, TensorDataset

from experiments.env.intrusion_game import IntrusionGame
from experiments.value_network.train import ValueNet


def _build_one_episode(seed: int, initial_p: float, max_steps: int = 8):
    """跑一局随机对弈，返回 (path_states, cumulative_attacker_reward)。

    description: 模拟既定攻击者路径+随机防守者响应，收集中间状态与累计攻方收益。
    """
    game = IntrusionGame(seed=seed, detection_prob=initial_p)
    game.reset()
    rng = np.random.default_rng(seed)
    states = []
    rewards = []
    while not game.is_terminal() and game._steps_taken < max_steps:
        s = game.state()
        states.append(s)
        a_acts = game.legal_actions("attacker")
        d_acts = game.legal_actions("defender")
        a = a_acts[int(rng.integers(len(a_acts)))]
        d = d_acts[int(rng.integers(len(d_acts)))]
        result = game.step(a, d)
        rewards.append(result.reward_attacker)
    # 终局额外加一帧
    states.append(game.state())
    return states, rewards


def _state_to_features(s, initial_p: float) -> np.ndarray:
    """将 IntrusionGame.State 转为 10 维特征向量。

    10 维特征：[phase, alerts, defender_budget, attacker_budget, initial_p,
              scan_events, exploit_events, dos_events, exfil_events, intrusion_active]
    """
    traffic = s.traffic or {}
    return np.array([
        float(s.phase),
        float(s.alerts),
        float(s.defender_budget),
        float(s.attacker_budget),
        float(initial_p),  # 锁定初始 p，避免检测概率漂移导致泄漏
        float(traffic.get("scan_events", 0.0)),
        float(traffic.get("exploit_events", 0.0)),
        float(traffic.get("dos_events", 0.0)),
        float(traffic.get("exfil_events", 0.0)),
        float(1.0 if s.intrusion_active else 0.0),
    ], dtype=np.float32)


def _state_to_value(s, initial_p: float) -> float:
    """§3.4 V(s) 启发式函数（与 MCTS._terminal_value 一致）。"""
    return (0.5 * s.phase
            - 0.2 * s.alerts
            + 0.05 * s.attacker_budget
            - 0.3 * initial_p)


def _build_dataset(n: int, initial_p: float, seed: int, max_steps: int = 8):
    """采集 (X, y) 数据集，X 为状态特征，y 为真实胜率代理（V(s) + 后续累积奖励）。"""
    rng = np.random.default_rng(seed)
    X, y = [], []
    for i in range(n):
        ep_seed = int(rng.integers(1, 1_000_000))
        states, rewards = _build_one_episode(ep_seed, initial_p, max_steps=max_steps)
        # 终局 + 历史中间状态
        avg_future_reward = float(np.mean(rewards)) if rewards else 0.0
        for s in states:
            X.append(_state_to_features(s, initial_p))
            y.append(_state_to_value(s, initial_p) + avg_future_reward)
    return np.array(X), np.array(y, dtype=np.float32)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--n-train", type=int, default=5000)
    parser.add_argument("--n-test", type=int, default=1000)
    parser.add_argument("--initial-p", type=float, default=0.40, help="初始检测概率（与主实验一致）")
    parser.add_argument("--out", type=str, default="experiments/runs/ablation_a_training")
    args = parser.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    # 设备
    DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"[A] 设备：{DEVICE}")
    print(f"[A] 采集数据集：train={args.n_train}, test={args.n_test}, initial_p={args.initial_p}")

    X_tr, y_tr = _build_dataset(args.n_train, args.initial_p, seed=42)
    X_te, y_te = _build_dataset(args.n_test, args.initial_p, seed=123)
    print(f"  训练样本：{X_tr.shape}, 测试样本：{X_te.shape}")
    print(f"  y 范围：train[{y_tr.min():.3f}, {y_tr.max():.3f}], test[{y_te.min():.3f}, {y_te.max():.3f}]")

    # 标准化（用训练集统计量）
    mu, sigma = X_tr.mean(0), X_tr.std(0) + 1e-6
    X_tr_norm = (X_tr - mu) / sigma
    X_te_norm = (X_te - mu) / sigma

    train_loader = DataLoader(
        TensorDataset(torch.from_numpy(X_tr_norm), torch.from_numpy(y_tr)),
        batch_size=args.batch_size, shuffle=True
    )
    X_te_t = torch.from_numpy(X_te_norm).to(DEVICE)
    y_te_t = torch.from_numpy(y_te).to(DEVICE)

    net = ValueNet(input_dim=10).to(DEVICE)
    opt = torch.optim.Adam(net.parameters(), lr=args.lr)
    loss_fn = torch.nn.MSELoss()

    history = {"epoch": [], "train_loss": [], "test_loss": [], "test_mae": []}

    for epoch in range(args.epochs):
        net.train()
        epoch_loss = 0.0
        for xb, yb in train_loader:
            xb, yb = xb.to(DEVICE), yb.to(DEVICE)
            opt.zero_grad()
            pred = net(xb)
            loss = loss_fn(pred, yb)
            loss.backward()
            opt.step()
            epoch_loss += loss.item() * len(xb)
        epoch_loss /= len(X_tr)

        net.eval()
        with torch.no_grad():
            test_pred = net(X_te_t)
            test_loss = loss_fn(test_pred, y_te_t).item()
            test_mae = (test_pred - y_te_t).abs().mean().item()

        history["epoch"].append(epoch)
        history["train_loss"].append(epoch_loss)
        history["test_loss"].append(test_loss)
        history["test_mae"].append(test_mae)

        if (epoch + 1) % 10 == 0 or epoch == 0:
            print(f"  epoch {epoch+1:3d} | train={epoch_loss:.4f} | test={test_loss:.4f} | test_mae={test_mae:.4f}")

    # 保存
    with open(out / "value_net_curve.json", "w") as f:
        json.dump(history, f, indent=2)

    # 保存模型（用于消融 D 的回放实验）
    torch.save({
        "state_dict": net.state_dict(),
        "mu": mu.tolist(),
        "sigma": sigma.tolist(),
        "input_dim": 10,
    }, out / "value_net.pt")

    # 绘图
    fig, ax = plt.subplots(1, 2, figsize=(12, 4))
    ax[0].plot(history["epoch"], history["train_loss"], label="train")
    ax[0].plot(history["epoch"], history["test_loss"], label="test")
    ax[0].set_xlabel("Epoch"); ax[0].set_ylabel("MSE Loss")
    ax[0].set_title("ValueNet Training Curve"); ax[0].legend(); ax[0].grid(alpha=0.3)
    ax[1].plot(history["epoch"], history["test_mae"], color="orange")
    ax[1].set_xlabel("Epoch"); ax[1].set_ylabel("Test MAE")
    ax[1].set_title("Generalization Error vs Epoch"); ax[1].grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out / "curve.png", dpi=120)
    print(f"\n[A] 完成。输出：{out}/curve.png, {out}/value_net_curve.json")

    # 诊断
    best_test = min(history["test_loss"])
    best_epoch = history["test_loss"].index(best_test)
    final_test = history["test_loss"][-1]
    print(f"\n[A] 诊断：")
    print(f"  最佳测试 loss：{best_test:.4f} @ epoch {best_epoch+1}")
    print(f"  最终测试 loss：{final_test:.4f} @ epoch {len(history['epoch'])}")
    if final_test > best_test * 1.2:
        print(f"  [!] 过拟合信号：最终 loss 比最佳高 {(final_test/best_test-1)*100:.1f}%")
    else:
        print(f"  [OK] 无明显过拟合（最终 loss ~= 最佳 loss）")


if __name__ == "__main__":
    main()
