"""使用 PyTorch + GPU 训练状态价值网络。

训练数据来源：真实网络流量特征（来自 CIC-IDS2017 Parquet 文件），
采样后归一化，用作 MCTS 搜索的快速启发式评估函数。

网络结构：3 层全连接网络（9 维输入 → 128 → 128 → 1）
训练方式：对比学习风格 — 攻击流量样本趋向高值，正常流量趋向低值

输出：
  experiments/value_network/value_net.pt   # 模型权重 + 归一化参数
  experiments/value_network/train_log.txt   # 训练日志

运行：
  python -m experiments.value_network.train
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from torch import Tensor
from torch.utils.data import DataLoader, TensorDataset

# ---------------------------------------------------------------------------
# 路径
# ---------------------------------------------------------------------------

_PROJECT_ROOT = Path(__file__).parent.parent.parent
_DATA_DIR     = _PROJECT_ROOT / "data" / "CIC-IDS2017"
_OUT_DIR      = Path(__file__).parent
_MODEL_PATH   = _OUT_DIR / "value_net.pt"
_LOG_PATH     = _OUT_DIR / "train_log.txt"

# ---------------------------------------------------------------------------
# 设备
# ---------------------------------------------------------------------------

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")


# ---------------------------------------------------------------------------
# 网络定义
# ---------------------------------------------------------------------------

class ValueNet(nn.Module):
    """3 层全连接价值网络，输入为 10 维状态特征，输出为标量价值。"""

    def __init__(self, input_dim: int = 10, hidden_dim: int = 128) -> None:
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.LayerNorm(hidden_dim),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(hidden_dim, hidden_dim),
            nn.LayerNorm(hidden_dim),
            nn.ReLU(),
            nn.Linear(hidden_dim, 1),
        )

    def forward(self, x: Tensor) -> Tensor:
        return self.net(x).squeeze(-1)


# ---------------------------------------------------------------------------
# 特征工程：从 Parquet 提取状态特征
# ---------------------------------------------------------------------------

# 与 experiments/env/state_encoder.py 的 FEATURE_NAMES 对齐
_STATE_FEATURES = [
    "phase",
    "alerts",
    "defender_budget",
    "attacker_budget",
    "detection_prob",
    "scan_events",
    "exploit_events",
    "dos_events",
    "exfil_events",
    "intrusion_active",
]

# CIC-IDS2017 Parquet 中的数值特征名映射（选取与攻防博弈最相关的特征）
_CIC_FEATURES = [
    "Flow Duration",
    "Total Fwd Packets",
    "Total Backward Packets",
    "Flow Bytes/s",
    "Flow Packets/s",
    "Fwd Packet Length Mean",
    "Bwd Packet Length Mean",
    "SYN Flag Count",
    "ACK Flag Count",
]


def load_cic_states(n_samples: int = 100_000, random_state: int = 42) -> tuple:
    """从 CIC-IDS2017 Parquet 文件采样并转换为博弈状态特征。

    Returns
    -------
    X : np.ndarray, shape (n_samples, 10)
        状态特征矩阵（归一化前）
    y : np.ndarray, shape (n_samples,)
        标签：1=攻击流量，0=正常流量（用于对比学习目标）
    """
    pq_files = sorted(_DATA_DIR.glob("*.parquet"))
    if not pq_files:
        print(f"[ERROR] CIC-IDS2017 Parquet 文件不存在: {_DATA_DIR}", file=sys.stderr)
        sys.exit(1)

    print(f"[数据加载] 发现 {len(pq_files)} 个 Parquet 文件 ...")

    # 等比例采样：攻击 / 正常各半
    attack_samples  = n_samples // 2
    benign_samples  = n_samples - attack_samples

    X_list: list = []
    y_list: list = []

    np.random.seed(random_state)
    remaining_attack  = attack_samples
    remaining_benign  = benign_samples

    for pfile in pq_files:
        if remaining_attack <= 0 and remaining_benign <= 0:
            break
        print(f"  处理 {pfile.name} ...")
        df = pd.read_parquet(pfile)

        # 分离攻击 / 正常
        if "Label" not in df.columns:
            continue
        is_attack = df["Label"] != "Benign"
        df_attack = df[is_attack]
        df_benign = df[~is_attack]

        # 采样
        n_att = min(remaining_attack, len(df_attack))
        n_ben = min(remaining_benign, len(df_benign))

        if n_att > 0:
            sample_att = df_attack.sample(n=n_att, random_state=random_state)
            for _, row in sample_att.iterrows():
                feat = _row_to_state_feat(row)
                X_list.append(feat)
                y_list.append(1.0)
            remaining_attack -= n_att

        if n_ben > 0:
            sample_ben = df_benign.sample(n=n_ben, random_state=random_state)
            for _, row in sample_ben.iterrows():
                feat = _row_to_state_feat(row)
                X_list.append(feat)
                y_list.append(0.0)
            remaining_benign -= n_ben

    X = np.array(X_list, dtype=np.float32)
    y = np.array(y_list, dtype=np.float32)

    print(f"[数据加载] 完成: {len(X):,} 样本 "
          f"(攻击={int(y.sum())}, 正常={int(len(y) - y.sum())})")

    # 替换 NaN / inf
    X = np.nan_to_num(X, nan=0.0, posinf=0.0, neginf=0.0)
    return X, y


def _row_to_state_feat(row: pd.Series) -> list:
    """将一行 CIC-IDS2017 数据映射为博弈状态特征。"""
    # 从流量特征中提取有意义的统计量
    flow_dur   = float(row.get("Flow Duration", 0)) / 1e6   # 归一化时长
    fwd_pkts   = float(row.get("Total Fwd Packets", 0))
    bwd_pkts   = float(row.get("Total Backward Packets", 0))
    fwd_bytes  = float(row.get("Flow Bytes/s", 0)) / 1e6
    fwd_pktlen = float(row.get("Fwd Packet Length Mean", 0))
    bwd_pktlen = float(row.get("Bwd Packet Length Mean", 0))
    syn_count  = float(row.get("SYN Flag Count", 0))
    ack_count  = float(row.get("ACK Flag Count", 0))

    # 简化为 10 维博弈状态特征（基于流量统计的启发式估计）
    return [
        0.0,              # phase（初始阶段）
        0.0,              # alerts（初始告警）
        10.0,             # defender_budget（固定初始预算）
        10.0,             # attacker_budget（固定初始预算）
        0.23,             # detection_prob（校准值）
        min(fwd_pkts / 1000.0, 10.0),   # scan_events（用前向包数近似）
        min(bwd_pkts / 1000.0, 10.0),   # exploit_events（用后向包数近似）
        min(syn_count / 100.0, 10.0),   # dos_events（用 SYN 计数近似）
        min(ack_count / 100.0, 10.0),   # exfil_events（用 ACK 计数近似）
        1.0,              # intrusion_active
    ]


# ---------------------------------------------------------------------------
# 训练
# ---------------------------------------------------------------------------

def train(
    epochs: int = 60,
    batch_size: int = 512,
    lr: float = 1e-3,
    n_samples: int = 100_000,
    seed: int = 42,
) -> ValueNet:
    """完整训练流程。"""
    torch.manual_seed(seed)
    np.random.seed(seed)

    # ---- 数据 ----
    X, y = load_cic_states(n_samples=n_samples, random_state=seed)

    # 归一化
    mean = X.mean(axis=0, keepdims=True)
    std  = X.std(axis=0, keepdims=True) + 1e-8
    X_norm = (X - mean) / std

    X_t = torch.from_numpy(X_norm).to(DEVICE)
    y_t = torch.from_numpy(y).to(DEVICE)

    dataset  = TensorDataset(X_t, y_t)
    loader   = DataLoader(dataset, batch_size=batch_size, shuffle=True, drop_last=True)

    # ---- 模型 ----
    model = ValueNet(input_dim=X.shape[1]).to(DEVICE)
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)
    criterion = nn.MSELoss()

    print(f"\n[训练] 设备={DEVICE}, epochs={epochs}, batch_size={batch_size}, lr={lr}")
    print(f"[训练] 模型参数: {sum(p.numel() for p in model.parameters()):,} 个")

    log_lines: list = []
    for epoch in range(epochs):
        model.train()
        total_loss = 0.0
        for batch_x, batch_y in loader:
            pred = model(batch_x)          # shape: (batch,)
            loss = criterion(pred, batch_y)  # 攻击=1，正常=0
            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            total_loss += loss.item()

        scheduler.step()
        avg_loss = total_loss / len(loader)

        # 评估：攻击样本均值 vs 正常样本均值
        model.eval()
        with torch.no_grad():
            idx_att  = (batch_y == 1)
            idx_ben  = (batch_y == 0)
            if idx_att.sum() > 0:
                att_mean = pred[idx_att].mean().item()
            else:
                att_mean = 0.0
            if idx_ben.sum() > 0:
                ben_mean = pred[idx_ben].mean().item()
            else:
                ben_mean = 0.0

        gap = att_mean - ben_mean
        lr_now = optimizer.param_groups[0]["lr"]

        if (epoch + 1) % 10 == 0 or epoch == 0:
            msg = (f"Epoch {epoch+1:3d}/{epochs} | "
                   f"loss={avg_loss:.4f} | "
                   f"att_mean={att_mean:.3f} | "
                   f"ben_mean={ben_mean:.3f} | "
                   f"gap={gap:.3f} | "
                   f"lr={lr_now:.2e}")
            print(msg)
            log_lines.append(msg)

    # ---- 保存 ----
    _OUT_DIR.mkdir(parents=True, exist_ok=True)
    ckpt = {
        "model_state_dict": model.state_dict(),
        # 保存为 torch.Tensor 以支持 weights_only=True 安全加载
        "mean":             torch.from_numpy(mean),
        "std":              torch.from_numpy(std),
        "feature_dim":      X.shape[1],
        "n_samples":        n_samples,
    }
    torch.save(ckpt, _MODEL_PATH)
    print(f"\n[完成] 模型已保存: {_MODEL_PATH}")

    with open(_LOG_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(log_lines))

    return model


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="训练价值网络")
    parser.add_argument("--epochs",    type=int,   default=60)
    parser.add_argument("--batch-size", type=int,  default=512)
    parser.add_argument("--lr",         type=float, default=1e-3)
    parser.add_argument("--n-samples", type=int,   default=100_000)
    parser.add_argument("--seed",      type=int,   default=42)
    args = parser.parse_args()

    print(f"PyTorch 版本: {torch.__version__}")
    print(f"CUDA 可用: {torch.cuda.is_available()}")
    if torch.cuda.is_available():
        print(f"GPU: {torch.cuda.get_device_name(0)}")

    train(
        epochs=args.epochs,
        batch_size=args.batch_size,
        lr=args.lr,
        n_samples=args.n_samples,
        seed=args.seed,
    )
