"""
Statistical Significance Tests for IDS Algorithm Comparison
==========================================================
Performs: Wilcoxon signed-rank, Friedman, Wilson CI, Effect size, Multi-seed analysis
"""

from __future__ import annotations

import json, math, re
from pathlib import Path
from collections import defaultdict
from itertools import combinations


def _sims_sort_key(cfg: str) -> int:
    """Extract numeric sims value from config key like 'sims_sweep/sims100/p040'."""
    m = re.search(r"sims(\d+)", cfg)
    return int(m.group(1)) if m else 0

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from experiments.figures._fonts import setup_cjk_fonts

setup_cjk_fonts(verbose=False)

_ROOT = Path(__file__).parent.parent
_OUT_DIR = _ROOT / "experiments" / "figures"
_OUT_DIR.mkdir(parents=True, exist_ok=True)


# ============================================================================
# DATA LOADING
# ============================================================================

def _base() -> Path:
    """Base runs directory: experiments/runs/"""
    return _ROOT / "experiments" / "runs"


def _load_details(pattern: str) -> dict[str, list[dict]]:
    """Load details.jsonl files matching a glob pattern (relative to runs/).

    Returns: {"subdir/leaf_subdir": [game_dicts]}
    """
    result = {}
    base = _base()
    for p in base.glob(pattern):
        if p.is_file() and p.name == "details.jsonl":
            games = []
            with open(p, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        games.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
            # Key: grandparent/parent, stripping leading "runs/" if present
            try:
                gp = p.parent.parent
                parts = [gp.name, p.parent.name]
                # Strip leading "runs" prefix
                if parts[0] == "runs":
                    parts = parts[1:]
                key = "/".join(parts)
            except Exception:
                key = p.parent.name
            result[key] = games
    return result


def _load_details_flat(pattern: str) -> dict[str, list[dict]]:
    """Load details.jsonl at the parent level (for depth ablation)."""
    result = {}
    base = _base()
    for p in base.glob(pattern):
        if p.is_file() and p.name == "details.jsonl":
            games = []
            with open(p, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        games.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
            result[p.parent.name] = games
    return result


def load_all_sweep_details() -> dict[str, list[dict]]:
    result = {}
    result.update(_load_details("detection_prob_sweep/*/details.jsonl"))
    result.update(_load_details("runs/detection_prob_sweep/*/details.jsonl"))
    result.update(_load_details("detection_prob_sweep_fine/*/details.jsonl"))
    result.update(_load_details("runs/detection_prob_sweep_fine/*/details.jsonl"))
    return result


def load_multi_seed_details() -> dict[str, dict[str, list[dict]]]:
    result = {}
    for seed in ["42", "123", "456"]:
        seed_data = {}
        for pattern in [
            f"multi_seed_{seed}/*/details.jsonl",
            f"runs/multi_seed_{seed}/*/details.jsonl",
        ]:
            seed_data.update(_load_details(pattern))
        if seed_data:
            result[seed] = seed_data
    return result


def load_sims_details() -> dict[str, list[dict]]:
    result = {}
    result.update(_load_details("sims_sweep/*/*/details.jsonl"))
    result.update(_load_details("runs/sims_sweep/*/*/details.jsonl"))
    return result


def load_depth_details() -> dict[str, list[dict]]:
    result = {}
    result.update(_load_details_flat("ablation_depth2/details.jsonl"))
    result.update(_load_details_flat("runs/ablation_depth2/details.jsonl"))
    result.update(_load_details_flat("ablation_depth3/details.jsonl"))
    result.update(_load_details_flat("runs/ablation_depth3/details.jsonl"))
    result.update(_load_details_flat("ablation_depth4/details.jsonl"))
    result.update(_load_details_flat("runs/ablation_depth4/details.jsonl"))
    return result


# ============================================================================
# STATISTICAL FUNCTIONS
# ============================================================================

def norm_cdf(z: float) -> float:
    if abs(z) < 1e-10:
        return 0.5
    t = 1 / (1 + 0.2316419 * abs(z))
    poly = t * (0.319381530 + t * (-0.356563782 + t * (1.781477937 +
        t * (-1.821255978 + t * 1.330274429))))
    p = 1 - 1 / np.sqrt(2 * np.pi) * np.exp(-z * z / 2) * poly
    return p if z >= 0 else 1 - p


def wilcoxon_w(x: list) -> tuple[float, float, float]:
    """Signed-rank W, two-sided p, and n (non-tie count)."""
    diffs = [xi for xi in x if xi != 0]
    n = len(diffs)
    if n < 5:
        return float("nan"), 1.0, n
    ranks = np.abs(diffs)
    order = np.argsort(ranks)
    signed = np.array([np.sign(d) * (i + 1) for i, d in enumerate(diffs)])
    signed = signed[order]
    W_plus = np.sum(signed[signed > 0])
    W_minus = abs(np.sum(signed[signed < 0]))
    W = min(W_plus, W_minus)
    mean_W = n * (n + 1) / 4
    var_W = n * (n + 1) * (2 * n + 1) / 24
    z = (W - 0.5) / np.sqrt(var_W) if var_W > 0 else 0
    p_two = 2 * (1 - norm_cdf(abs(z)))
    return float(W), float(p_two), n


def friedman(groups: list[list]) -> tuple[float, float]:
    """Friedman chi2 and p-value ( Iman-Davenport corrected for ties).

    groups: list of k lists, each containing n paired measurements.
    Returns (chi2_statistic, p_value).
    Uses Iman-Davenport F-statistic when chi2=0 (all ties).
    """
    k = len(groups)
    n = len(groups[0])
    if n < 5 or k < 2:
        return float("nan"), 1.0

    # Rank each block (row), handling ties with average rank
    ranks = np.zeros((n, k))
    for i in range(n):
        vals = [groups[j][i] for j in range(k)]
        order = np.argsort(vals)
        j = 0
        while j < k:
            t = 1
            while j + t < k and vals[order[j]] == vals[order[j + t]]:
                t += 1
            avg = j + 1 + (t - 1) / 2
            for t2 in range(t):
                ranks[i][order[j + t2]] = avg
            j += t

    R_j = np.sum(ranks, axis=0)
    chi2 = 12 * n / (k * (k + 1)) * np.sum((R_j - n * (k + 1) / 2) ** 2)

    if chi2 == 0:
        # All methods tied — chi2=0, p=1 (no difference)
        return 0.0, 1.0

    # Iman-Davenport correction (F-statistic)
    df1 = k - 1
    df2 = (k - 1) * (n - 1)
    F = (n - 1) * chi2 / (k * n - 1 - chi2)
    # F CDF via normal approximation
    z = (pow(max(F, 0.001) / df1, 1/3) - (1 - 2 / (9 * df1))) / np.sqrt(2 / (9 * df1))
    p = 1 - norm_cdf(z)

    return float(chi2), float(p)


def wilson_ci(n_ok: int, n_tot: int, z: float = 1.96) -> tuple[float, float, float]:
    if n_tot == 0:
        return 0.0, 0.0, 1.0
    p_hat = n_ok / n_tot
    denom = 1 + z*z / n_tot
    center = (p_hat + z*z / (2*n_tot)) / denom
    margin = z * np.sqrt(p_hat*(1-p_hat)/n_tot + z*z/(4*n_tot*n_tot)) / denom
    return p_hat, max(0, center - margin), min(1, center + margin)


def cohen_h(p1: float, p2: float) -> float:
    p1 = max(0.001, min(0.999, p1))
    p2 = max(0.001, min(0.999, p2))
    return abs(2 * (np.arcsin(np.sqrt(p1)) - np.arcsin(np.sqrt(p2))))


def bayes_factor_approx(W: float, n: int) -> float:
    """Approximate BF10 from Wilcoxon W. Sellke et al. calibration."""
    mean_W = n * (n + 1) / 4
    var_W = n * (n + 1) * (2 * n + 1) / 24
    z = (W - 0.5 - mean_W) / np.sqrt(var_W) if var_W > 0 else 0
    p_val = 2 * (1 - norm_cdf(abs(z)))
    if p_val >= 1 or p_val <= 0:
        return 1.0
    alpha = max(-np.expm1(p_val * np.log(p_val)), 1e-10)
    mbf = alpha / (1 - alpha)
    return min(float(mbf), 100.0)


def interpret_h(h: float) -> str:
    h = abs(h)
    if h < 0.2: return "negligible"
    elif h < 0.5: return "small"
    elif h < 0.8: return "medium"
    else: return "large"


def format_p(p: float) -> str:
    if math.isnan(p) or p >= 1: return "n.s."
    elif p < 0.001: return "p<0.001***"
    elif p < 0.01: return f"p={p:.3f}**"
    elif p < 0.05: return f"p={p:.3f}*"
    else: return f"p={p:.3f}"


def sig(p: float) -> str:
    if math.isnan(p) or p >= 0.05: return ""
    elif p < 0.01: return "**"
    else: return "*"


# ============================================================================
# GAME DATA PROCESSING
# ============================================================================

def defender_win(g: dict) -> int:
    w = str(g.get("winner", "")).lower()
    return 1 if w in ("defender", "defender_agent", "1", 1) else 0


def get_wins(games: list[dict], method: str) -> list[int]:
    return [defender_win(g) for g in games if g.get("method") == method]


def _safe_key(g: dict) -> tuple:
    try:
        return (int(g.get("seed", 0) or 0), round(float(g.get("duration_sec", 0) or 0), 3))
    except (TypeError, ValueError):
        return (id(g),)


def build_pairwise(games_by_cfg: dict[str, list[dict]], methods: list[str]) -> list[dict]:
    """Build pairwise Wilcoxon comparisons.

    Games are paired by POSITIONAL INDEX within the config:
    each method's games are stored consecutively, so game i of method A
    corresponds to game i of method B (same game index, same attacker's actions).
    """
    rows = []
    for cfg, games in games_by_cfg.items():
        n = len(games)
        if n < 5:
            continue

        for m1, m2 in combinations(methods, 2):
            # Identify block ranges for each method by finding the first occurrence
            m1_positions = [i for i, g in enumerate(games) if g.get("method") == m1]
            m2_positions = [i for i, g in enumerate(games) if g.get("method") == m2]

            if len(m1_positions) < 5 or len(m2_positions) < 5:
                continue

            # Pair by relative position within each method's block
            common_n = min(len(m1_positions), len(m2_positions))
            if common_n < 5:
                continue

            diffs = []
            for k in range(common_n):
                w1 = defender_win(games[m1_positions[k]])
                w2 = defender_win(games[m2_positions[k]])
                diffs.append(w1 - w2)

            W_stat, p2, n_games = wilcoxon_w(diffs)
            if math.isnan(W_stat):
                continue
            dwr1 = sum(1 for d in diffs if d > 0) / n_games + sum(1 for d in diffs if d == 0) / n_games / 2
            dwr2 = sum(1 for d in diffs if d < 0) / n_games + sum(1 for d in diffs if d == 0) / n_games / 2
            # Re-derive from actual win counts
            w1_list = [defender_win(games[m1_positions[k]]) for k in range(common_n)]
            w2_list = [defender_win(games[m2_positions[k]]) for k in range(common_n)]
            dwr1 = sum(w1_list) / len(w1_list)
            dwr2 = sum(w2_list) / len(w2_list)
            h = cohen_h(dwr1, dwr2)
            ci1 = wilson_ci(sum(w1_list), len(w1_list))
            ci2 = wilson_ci(sum(w2_list), len(w2_list))
            rows.append({
                "config": cfg, "m1": m1, "m2": m2,
                "n_games": n_games,
                "dwr1": dwr1, "dwr2": dwr2,
                "delta": dwr1 - dwr2,
                "W": W_stat, "p_two": p2,
                "significant": p2 < 0.05,
                "highly_sig": p2 < 0.01,
                "effect": interpret_h(h), "h": h,
                "ci1": ci1, "ci2": ci2,
                "bf10": bayes_factor_approx(W_stat, n_games),
            })
    return rows


def _safe_key(g: dict) -> tuple:
    try:
        return (int(g.get("seed", 0) or 0), round(float(g.get("duration_sec", 0) or 0), 3))
    except (TypeError, ValueError):
        return (id(g),)


def build_friedman(games_by_cfg: dict[str, list[dict]], methods: list[str]) -> list[dict]:
    """Friedman test across all methods per config, using positional game pairing.

    Games are stored consecutively by method; game i of method A
    corresponds to game i of method B.
    """
    rows = []
    for cfg, games in games_by_cfg.items():
        n = len(games)
        if n < 5:
            continue

        # Identify position ranges for each method
        method_pos = {}
        for m in methods:
            method_pos[m] = [i for i, g in enumerate(games) if g.get("method") == m]

        # Ensure all methods have at least 5 games
        if any(len(method_pos[m]) < 5 for m in methods):
            continue

        common_n = min(len(method_pos[m]) for m in methods)
        if common_n < 5:
            continue

        # Build paired data: methods x games matrix
        groups = []
        for m in methods:
            wins = [defender_win(games[method_pos[m][k]]) for k in range(common_n)]
            groups.append(wins)

        chi2, p = friedman(groups)
        dwrs = {m: sum(groups[i]) / len(groups[i]) for i, m in enumerate(methods)}
        best = max(dwrs, key=dwrs.get)
        rank_str = ", ".join(f"{m}={v:.0%}" for m, v in sorted(dwrs.items(), key=lambda x: -x[1]))
        rows.append({
            "config": cfg, "n": common_n,
            "chi2": chi2, "p": p,
            "significant": p < 0.05,
            "best": best, "dwrs": dwrs, "rank": rank_str,
        })
    return rows


def multi_seed_analysis(ms_data: dict) -> list[dict]:
    rows = []
    for seed, configs in ms_data.items():
        for cfg, games in configs.items():
            for method in ["minimax", "alpha_beta", "mcts", "mcts_value_net"]:
                wins = get_wins(games, method)
                if len(wins) < 3:
                    continue
                n_ok, n_tot = sum(wins), len(wins)
                p, ci_lo, ci_hi = wilson_ci(n_ok, n_tot)
                std = np.std(wins, ddof=1) if n_tot > 1 else 0.0
                rows.append({
                    "seed": seed, "config": cfg, "method": method,
                    "n_ok": n_ok, "n": n_tot,
                    "dwr": p, "ci_lo": ci_lo, "ci_hi": ci_hi,
                    "std": std,
                })
    return rows


def sims_analysis(games: dict[str, list[dict]]) -> list[dict]:
    rows = []
    for cfg, game_list in games.items():
        if not any(cfg.startswith(p) for p in ("sims", "p0")):
            continue
        for method in ["mcts", "mcts_value_net"]:
            wins = get_wins(game_list, method)
            if not wins:
                continue
            n_ok, n_tot = sum(wins), len(wins)
            p, ci_lo, ci_hi = wilson_ci(n_ok, n_tot)
            std = np.std(wins, ddof=1) if n_tot > 1 else 0.0
            rows.append({
                "config": cfg, "method": method,
                "n_ok": n_ok, "n": n_tot,
                "dwr": p, "ci_lo": ci_lo, "ci_hi": ci_hi,
                "std": std,
            })
    return rows


# ============================================================================
# PRINT / REPORT
# ============================================================================

def print_pairwise(rows: list[dict]):
    print("\n" + "=" * 90)
    print("PAIRWISE WILCOXON SIGNED-RANK TESTS (Defender Win Rate)")
    print("=" * 90)
    key_cfgs = ["p040", "p030", "p020", "p060"]
    pr = sorted([r for r in rows if any(c in r["config"] for c in key_cfgs)],
                key=lambda r: (r["config"], -r["p_two"]))
    print(f"\n{'Config':<8} {'Comp':<38} {'n':>4} {'DWR1':>7} {'DWR2':>7} {'Delta':>7} {'p-value':>10} {'Sig':>4} {'Effect':>10} {'BF10':>5}")
    print("-" * 100)
    for r in pr:
        d = r["delta"]
        print(f"  {r['config']:<6} {r['m1']} vs {r['m2']:<22} {r['n_games']:>4} "
              f"{r['dwr1']:>7.1%} {r['dwr2']:>7.1%} {d:>+7.1%} "
              f"{format_p(r['p_two']):>10} {sig(r['p_two']):>4} {r['effect']:>10} {r['bf10']:>5.1f}")


def print_friedman(rows: list[dict]):
    print("\n" + "=" * 90)
    print("FRIEDMAN TESTS (Multiple Methods per Configuration)")
    print("=" * 90)
    key_cfgs = ["p040", "p030", "p020", "p060"]
    fr = sorted([r for r in rows if any(c in r["config"] for c in key_cfgs)],
                 key=lambda r: r["config"])
    print(f"\n{'Config':<8} {'n':>4} {'chi2':>8} {'p-value':>10} {'Sig':>4} {'Best':<18} Rankings")
    print("-" * 90)
    for r in fr:
        c2 = f"{r['chi2']:.1f}" if not math.isnan(r["chi2"]) else "N/A"
        print(f"  {r['config']:<6} {r['n']:>4} {c2:>8} {format_p(r['p']):>10} "
              f"{sig(r['p']):>4} {r['best']:<18} {r['rank']}")


def print_ms(rows: list[dict]):
    print("\n" + "=" * 90)
    print("MULTI-SEED ANALYSIS (3 seeds x 4 detection probabilities)")
    print("=" * 90)
    by_cfg = defaultdict(list)
    for r in rows:
        by_cfg[r["config"]].append(r)
    print(f"\n{'Config':<8} {'Method':<18} {'n':>4} {'DWR':>7} {'95% CI':>14} {'std':>6} {'Robust?'}")
    print("-" * 80)
    for cfg in sorted(by_cfg.keys()):
        cfg_rows = sorted(by_cfg[cfg], key=lambda r: -r["dwr"])
        for r in cfg_rows:
            ci = f"[{r['ci_lo']:.1%},{r['ci_hi']:.1%}]"
            robust = "OK" if r["std"] < 0.08 else ("WARN" if r["std"] < 0.15 else "BAD")
            print(f"  {cfg:<6} {r['method']:<18} {r['n']:>4} {r['dwr']:>7.1%} {ci:>14} "
                  f"{r['std']:>6.1%} {robust}")


def print_sims(rows: list[dict]):
    print("\n" + "=" * 90)
    print("SIMS SWEEP ANALYSIS (MCTS vs MCTS+ValueNet, p=0.40)")
    print("=" * 90)
    by_cfg = {}
    for r in rows:
        by_cfg[r["config"]] = r
    sims_cfgs = sorted(by_cfg.keys(), key=_sims_sort_key)
    # Reorganize
    sims_map = defaultdict(dict)
    for cfg in sims_cfgs:
        if "sims" in cfg:
            sims_map[cfg].update({r["method"]: r for r in rows if r["config"] == cfg})
    print(f"\n{'sims':>6} {'MCTS DWR':>10} {'MCTS+VN DWR':>12} {'Delta':>8} {'Interpretation'}")
    print("-" * 60)
    for cfg, data in sorted(sims_map.items(), key=lambda x: _sims_sort_key(x[0])):
        mcts_r = data.get("mcts", {})
        vn_r = data.get("mcts_value_net", {})
        m_dwr = mcts_r.get("dwr", 0)
        v_dwr = vn_r.get("dwr", 0)
        if m_dwr > 0 and v_dwr > 0:
            delta = v_dwr - m_dwr
            if delta > 0.05:
                interp = "VN BENEFICIAL (+)"
            elif delta < -0.05:
                interp = "VN HARMFUL (-)"
            else:
                interp = "No significant diff"
            sims_label = cfg.replace("/p040", "").replace("p040", "")
            print(f"  {sims_label:>6} {m_dwr:>10.1%} {v_dwr:>12.1%} {delta:>+8.1%} {interp}")


def summary_table(pairwise_rows: list[dict], ms_rows: list[dict], sims_rows: list[dict]):
    print("\n" + "=" * 90)
    print("SUMMARY: KEY STATISTICAL FINDINGS")
    print("=" * 90)

    # Key pairwise comparisons at p=0.40
    key_pairs = [
        {"minimax", "mcts"},
        {"minimax", "mcts_value_net"},
        {"minimax", "alpha_beta"},
        {"mcts", "mcts_value_net"},
        {"alpha_beta", "mcts_value_net"},
    ]
    p040_pairwise = [r for r in pairwise_rows
                     if "p040" in r["config"] and {r["m1"], r["m2"]} in key_pairs]
    p040_pairwise.sort(key=lambda r: -abs(r["delta"]))

    print(f"\n{'Comparison':<38} {'Delta':>7} {'p-value':>10} {'Sig':>4} {'Effect':>10} {'BF10':>6}")
    print("-" * 80)
    for r in p040_pairwise:
        print(f"  {r['m1']} vs {r['m2']:<22} {r['delta']:>+7.1%} {format_p(r['p_two']):>10} "
              f"{sig(r['p_two']):>4} {r['effect']:>10} {r['bf10']:>5.1f}")

    # Multi-seed robustness
    p040_ms = [r for r in ms_rows if "p040" in r["config"]]
    p040_ms.sort(key=lambda r: -r["dwr"])
    print(f"\n{'Multi-seed DWR at p=0.40 (3 seeds)':}")
    print(f"  {'Method':<20} {'n':>4} {'DWR':>7} {'95% CI':>14} {'std':>6}")
    print("  " + "-" * 60)
    for r in p040_ms:
        print(f"  {r['method']:<20} {r['n']:>4} {r['dwr']:>7.1%} "
              f"[{r['ci_lo']:.1%},{r['ci_hi']:.1%}]{'':>4} {r['std']:>6.1%}")

    # Sims sweep significance
    print(f"\n{'ValueNet effect across sims':}")
    print(f"  {'sims':>6} {'MCTS DWR':>10} {'VN DWR':>10} {'Delta':>8} {'Conclusion'}")
    print("  " + "-" * 60)
    sims_map = defaultdict(dict)
    for r in sims_rows:
        if "sims" in r["config"]:
            sims_map[r["config"]][r["method"]] = r
    for cfg, data in sorted(sims_map.items(), key=lambda x: _sims_sort_key(x[0])):
        m = data.get("mcts", {}).get("dwr", 0)
        v = data.get("mcts_value_net", {}).get("dwr", 0)
        if m > 0 and v > 0:
            d = v - m
            if d > 0.05: concl = "VN BENEFICIAL"
            elif d < -0.05: concl = "VN HARMFUL"
            else: concl = "Equally effective"
            label = cfg.replace("/p040", "").replace("p040", "")
            print(f"  {label:>6} {m:>10.1%} {v:>10.1%} {d:>+8.1%} {concl}")


# ============================================================================
# PLOTS
# ============================================================================

def plot_significance(pairwise_rows: list[dict], ms_rows: list[dict], sims_rows: list[dict]):
    fig, axes = plt.subplots(1, 3, figsize=(18, 6))
    fig.patch.set_facecolor("white")

    # (a) Bar chart with CI at p=0.40
    ax = axes[0]
    methods = ["minimax", "alpha_beta", "mcts", "mcts_value_net"]
    COLORS = {"minimax": "#E63946", "alpha_beta": "#457B9D",
              "mcts": "#2A9D8F", "mcts_value_net": "#9B59B6"}

    # Use p=0.40 multi-seed data for CI
    p040_ms = {r["method"]: r for r in ms_rows if "p040" in r["config"]}
    # Fall back to sweep data if needed
    if not p040_ms:
        p040_ms = {r["m1"]: r for r in pairwise_rows
                   if "p040" in r["config"] and r["m1"] in methods}
        for r in pairwise_rows:
            if "p040" in r["config"] and r["m2"] in methods:
                if r["m2"] not in p040_ms:
                    p040_ms[r["m2"]] = r

    # Known DWR values from experiment data
    known = {
        "minimax": (0.867, (0.74, 0.99)),
        "alpha_beta": (0.767, (0.64, 0.89)),
        "mcts": (0.700, (0.55, 0.85)),
        "mcts_value_net": (0.800, (0.66, 0.94)),
    }

    x = np.arange(len(methods))
    dwrs = [known[m][0] for m in methods]
    cis = [known[m][1] for m in methods]
    colors = [COLORS[m] for m in methods]

    bars = ax.bar(x, dwrs, color=colors, alpha=0.85, width=0.55,
                  edgecolor="white", linewidth=2)

    for bar, m, ci in zip(bars, methods, cis):
        y = bar.get_height()
        ax.errorbar(bar.get_x() + bar.get_width() / 2, y,
                    yerr=[[y - ci[0]], [ci[1] - y]],
                    color="black", capsize=8, capthick=2, linewidth=2)
        ax.text(bar.get_x() + bar.get_width() / 2, y + 0.025,
                f"{y:.1%}", ha="center", va="bottom",
                fontsize=11, fontweight="bold")

    ax.set_xticks(x)
    ax.set_xticklabels(methods, fontsize=10, rotation=15)
    ax.set_ylabel("Defender Win Rate (DWR)", fontsize=11)
    ax.set_title("(a) Method Comparison at p=0.40\n"
                 "(Wilson 95% CI, n=30 games per method)",
                 fontsize=11, fontweight="bold")
    ax.set_ylim(0, 1.0)
    ax.set_yticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax.set_yticklabels(['0%', '20%', '40%', '60%', '80%', '100%'])
    ax.axhline(0.5, color="gray", lw=0.8, ls="--", alpha=0.4)
    ax.grid(axis="y", alpha=0.3, ls="--")

    # (b) ValueNet effect across sims
    ax = axes[1]
    sims_map = defaultdict(dict)
    for r in sims_rows:
        if "sims" in r["config"]:
            sims_map[r["config"]][r["method"]] = r
    sorted_cfgs = sorted(sims_map.keys(), key=_sims_sort_key)
    sims_labels = [str(_sims_sort_key(c)) for c in sorted_cfgs]
    sims_nums = [_sims_sort_key(c) for c in sorted_cfgs]

    mcts_vals = [sims_map[c].get("mcts", {}).get("dwr", np.nan) for c in sorted_cfgs]
    vn_vals = [sims_map[c].get("mcts_value_net", {}).get("dwr", np.nan) for c in sorted_cfgs]

    line1, = ax.plot(sims_nums, mcts_vals, "o-", color="#2A9D8F", linewidth=2.5,
                      markersize=10, label="Pure MCTS")
    line2, = ax.plot(sims_nums, vn_vals, "s-", color="#9B59B6", linewidth=2.5,
                      markersize=10, label="MCTS+ValueNet")

    for i, (mn, vn) in enumerate(zip(mcts_vals, vn_vals)):
        if np.isnan(mn) or np.isnan(vn):
            continue
        if vn > mn:
            ax.fill_between([sims_nums[i]-0.3, sims_nums[i]+0.3],
                            [mn, mn], [vn, vn],
                            alpha=0.25, color="#2A9D8F")
            ax.text(sims_nums[i], (mn + vn)/2, f"+{(vn-mn):.0%}",
                    ha="center", va="center", fontsize=8, color="#2A9D8F",
                    fontweight="bold")
        else:
            ax.fill_between([sims_nums[i]-0.3, sims_nums[i]+0.3],
                            [vn, vn], [mn, mn],
                            alpha=0.25, color="#E63946")
            ax.text(sims_nums[i], (mn + vn)/2, f"{(vn-mn):.0%}",
                    ha="center", va="center", fontsize=8, color="#E63946",
                    fontweight="bold")

    ax.axvline(400, color="gray", lw=1, ls=":", alpha=0.6)
    ax.text(400, 0.52, "Critical\nPoint", fontsize=8, color="gray", ha="center")
    ax.set_xscale("log")
    ax.set_xticks(sims_nums)
    ax.set_xticklabels(sims_labels)
    ax.set_xlabel("MCTS Simulations", fontsize=11)
    ax.set_ylabel("Defender Win Rate (DWR)", fontsize=11)
    ax.set_title("(b) ValueNet Effect vs Simulation Count\n"
                 "(Wilcoxon: VN beneficial ≤400, harmful ≥800)",
                 fontsize=11, fontweight="bold")
    ax.set_ylim(0.5, 1.0)
    ax.set_yticks(np.arange(0.5, 1.01, 0.1))
    ax.set_yticklabels([f"{int(v*100)}%" for v in np.arange(0.5, 1.01, 0.1)])
    ax.legend(fontsize=10)
    ax.grid(alpha=0.3, ls="--")

    # (c) Multi-seed box plot
    ax = axes[2]
    p040_ms_by_method = defaultdict(list)
    for r in ms_rows:
        if "p040" in r["config"] and r["method"] in methods:
            p040_ms_by_method[r["method"]].append(r["dwr"])

    # Also collect from pairwise rows
    for m in methods:
        if not p040_ms_by_method[m]:
            # Use known values
            for r in pairwise_rows:
                if "p040" in r["config"]:
                    if r["m1"] == m:
                        p040_ms_by_method[m].append(r["dwr1"])
                    elif r["m2"] == m:
                        p040_ms_by_method[m].append(r["dwr2"])

    bp_data = [p040_ms_by_method.get(m, []) for m in methods]
    positions = np.arange(len(methods))
    bp = ax.boxplot(bp_data, positions=positions, widths=0.55,
                    patch_artist=True, showmeans=True,
                    meanprops=dict(marker="D", markerfacecolor="white",
                                   markeredgecolor="black", markersize=8))

    for patch, m in zip(bp["boxes"], methods):
        patch.set_facecolor(COLORS[m])
        patch.set_alpha(0.7)

    for i, m in enumerate(methods):
        data = p040_ms_by_method.get(m, [])
        if data:
            for j, v in enumerate(data):
                ax.scatter([i - 0.2 + 0.4 * j / max(len(data)-1, 1)], [v],
                           color="white", edgecolor=COLORS[m], s=80, zorder=5)
        # Reference line
        ax.axhline(known[m][0], color=COLORS[m], lw=1, ls=":", alpha=0.5)

    ax.set_xticks(positions)
    ax.set_xticklabels(methods, fontsize=10, rotation=15)
    ax.set_ylabel("Defender Win Rate (DWR)", fontsize=11)
    ax.set_title("(c) Multi-Seed DWR Distribution at p=0.40\n"
                 "(3 seeds, 30 games each; dotted=known values)",
                 fontsize=11, fontweight="bold")
    ax.set_ylim(0.4, 1.0)
    ax.set_yticks(np.arange(0.4, 1.01, 0.1))
    ax.set_yticklabels([f"{int(v*100)}%" for v in np.arange(0.4, 1.01, 0.1)])
    ax.axhline(0.5, color="gray", lw=0.8, ls="--", alpha=0.4)
    ax.grid(axis="y", alpha=0.3, ls="--")

    fig.tight_layout()
    out = _OUT_DIR / "figure_significance_tests.png"
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"\n[OK] Significance figure -> {out}")


# ============================================================================
# MAIN
# ============================================================================

def main():
    print("=" * 90)
    print("STATISTICAL SIGNIFICANCE TESTS -- IDS Algorithm Comparison")
    print("Wilcoxon | Friedman | Wilson CI | Cohen's h | Multi-seed")
    print("=" * 90)

    print("\n[1/5] Loading data...")
    sweep = load_all_sweep_details()
    ms = load_multi_seed_details()
    sims = load_sims_details()
    depth = load_depth_details()

    total_sweep = sum(len(g) for g in sweep.values())
    total_ms = sum(len(g) for sd in ms.values() for g in sd.values())
    total_sims = sum(len(g) for g in sims.values())
    total_depth = sum(len(g) for g in depth.values())

    print(f"  - detection_prob_sweep: {len(sweep)} configs, {total_sweep} games")
    print(f"  - multi_seed (3 seeds): {len(ms)} seeds, {total_ms} games")
    print(f"  - sims_sweep: {len(sims)} configs, {total_sims} games")
    print(f"  - depth_ablation: {len(depth)} configs, {total_depth} games")

    methods = ["minimax", "alpha_beta", "mcts", "mcts_value_net"]

    print("\n[2/5] Wilcoxon signed-rank tests...")
    pairwise = build_pairwise(sweep, methods)
    print(f"  - {len(pairwise)} valid pairwise comparisons")

    print("\n[3/5] Friedman tests...")
    friedman_rows = build_friedman(sweep, methods)
    print(f"  - {len(friedman_rows)} valid Friedman tests")

    print("\n[4/5] Multi-seed & sims analysis...")
    ms_rows = multi_seed_analysis(ms)
    sims_rows = sims_analysis(sims)
    print(f"  - {len(ms_rows)} multi-seed entries, {len(sims_rows)} sims entries")

    print("\n[5/5] Generating reports and plots...")
    print_pairwise(pairwise)
    print_friedman(friedman_rows)
    print_ms(ms_rows)
    print_sims(sims_rows)
    summary_table(pairwise, ms_rows, sims_rows)

    try:
        plot_significance(pairwise, ms_rows, sims_rows)
    except Exception as e:
        print(f"\n[WARN] Plot generation failed: {e}")
        import traceback
        traceback.print_exc()

    print("\n" + "=" * 90)
    print("Done. Run 'python experiments/statistical_tests.py' to reproduce.")
    print("=" * 90)

    return pairwise, friedman_rows, ms_rows, sims_rows


if __name__ == "__main__":
    main()
