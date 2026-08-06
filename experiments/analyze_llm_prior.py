"""分析 LLM Prior 实验数据，量化 TorchValueNet prior vs heuristic prior 的效果差异。"""

import json, math
from pathlib import Path
from collections import defaultdict
from itertools import combinations
import numpy as np

_ROOT = Path(__file__).parent.parent          # → D:\project\ai-MCTS
RUNS = _ROOT / "experiments" / "runs"       # → D:\project\ai-MCTS\experiments\runs


def _find_file(filename: str, parent_name: str) -> Path | None:
    """Find a file by filename that lives under a directory named parent_name.

    Searches both RUNS/ and RUNS/runs/ trees.
    """
    for base in [RUNS / "runs", RUNS]:
        for p in base.rglob(filename):
            if p.parent.name == parent_name:
                return p
    return None


def _find_file2(filename: str, parent1: str, parent2: str) -> Path | None:
    """Find a file under RUNS/[runs/]parent1/parent2/filename."""
    for base in [RUNS / "runs", RUNS]:
        for p in base.rglob(filename):
            parts = p.parent.parts
            if len(parts) >= 2 and parts[-1] == parent2 and parts[-2] == parent1:
                return p
    return None


def norm_cdf(z):
    if abs(z) < 1e-10:
        return 0.5
    t = 1 / (1 + 0.2316419 * abs(z))
    poly = t * (0.319381530 + t * (-0.356563782 + t * (1.781477937 +
        t * (-1.821255978 + t * 1.330274429))))
    p = 1 - 1 / np.sqrt(2 * np.pi) * math.exp(-z * z / 2) * poly
    return p if z >= 0 else 1 - p


def wilcoxon_w(diffs):
    diffs_nonzero = [d for d in diffs if d != 0]
    n = len(diffs_nonzero)
    if n < 5:
        return float("nan"), 1.0, n
    ranked = [(abs(d), math.copysign(1, d) * (i + 1)) for i, d in enumerate(diffs_nonzero)]
    ranked.sort()
    W_plus = sum(r for _, r in ranked if r > 0)
    W_minus = abs(sum(r for _, r in ranked if r < 0))
    W = min(W_plus, W_minus)
    mean_W = n * (n + 1) / 4
    var_W = n * (n + 1) * (2 * n + 1) / 24
    z = (W - 0.5) / math.sqrt(var_W) if var_W > 0 else 0
    p_two = 2 * (1 - norm_cdf(abs(z)))
    return float(W), float(p_two), n


def wilson_ci(n_ok, n_tot, z=1.96):
    if n_tot == 0:
        return 0.0, 0.0, 1.0
    p_hat = n_ok / n_tot
    denom = 1 + z*z / n_tot
    center = (p_hat + z*z / (2*n_tot)) / denom
    margin = z * math.sqrt(p_hat*(1-p_hat)/n_tot + z*z/(4*n_tot*n_tot)) / denom
    return p_hat, max(0, center - margin), min(1, center + margin)


def cohen_h(p1, p2):
    p1 = max(0.001, min(0.999, p1))
    p2 = max(0.001, min(0.999, p2))
    return abs(2 * (math.asin(math.sqrt(p1)) - math.asin(math.sqrt(p2))))


def defender_win(g):
    w = str(g.get("winner", "")).lower()
    return 1 if w in ("defender", "defender_agent", "1", 1) else 0


def load_details(p):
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
    return games


def load_summary(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def method_positions(games, method):
    return [i for i, g in enumerate(games) if g.get("method") == method]


def pairwise_wilcoxon(games, m1, m2):
    pos1 = method_positions(games, m1)
    pos2 = method_positions(games, m2)
    n = min(len(pos1), len(pos2))
    if n < 5:
        return None
    w1 = [defender_win(games[pos1[i]]) for i in range(n)]
    w2 = [defender_win(games[pos2[i]]) for i in range(n)]
    diffs = [a - b for a, b in zip(w1, w2)]
    W, p2, n_diff = wilcoxon_w(diffs)
    if math.isnan(W):
        return None
    dwr1 = sum(w1) / len(w1)
    dwr2 = sum(w2) / len(w2)
    ci1 = wilson_ci(sum(w1), len(w1))
    ci2 = wilson_ci(sum(w2), len(w2))
    h = cohen_h(dwr1, dwr2)
    return dict(n=n, dwr1=dwr1, dwr2=dwr2, delta=dwr1-dwr2,
                W=W, p=p2, ci1=ci1, ci2=ci2, h=h)


def interpret_h(h):
    h = abs(h)
    if h < 0.2:
        return "negligible"
    elif h < 0.5:
        return "small"
    elif h < 0.8:
        return "medium"
    else:
        return "large"


def sig(p):
    if math.isnan(p) or p >= 0.05:
        return ""
    elif p < 0.01:
        return "**"
    else:
        return "*"


def main():
    print("=" * 90)
    print("LLM PRIOR ANALYSIS: TorchValueNet prior (--gpu) vs heuristic prior")
    print("=" * 90)

    # =========================================================================
    # Exp 1: balance_calibrated_d3s200 (heuristic prior, no --gpu)
    # =========================================================================
    print("\n\n" + "=" * 90)
    print("[DATA 1] balance_calibrated_d3s200 (HEURISTIC prior, no --gpu)")
    print("Config: p~0.41, depth=3, sims=200, n=20")
    print("=" * 90)

    p1_details = _find_file("details.jsonl", "balance_calibrated_d3s200")
    p1_summary = _find_file("summary.json", "balance_calibrated_d3s200")

    if p1_details and p1_summary:
        exp1_games = load_details(p1_details)
        exp1_sum = load_summary(p1_summary)
        print(f"  Found: {p1_details}")
        print("\n  Method Summary:")
        for m in ["minimax", "alpha_beta", "mcts", "mcts_prior"]:
            if m in exp1_sum:
                s = exp1_sum[m]
                p, ci_lo, ci_hi = wilson_ci(s["defender_wins"], s["games"])
                print(f"  {m:15s}: DWR={s['defender_win_rate']:.1%} "
                      f"[{ci_lo:.1%},{ci_hi:.1%}], time={s['avg_decision_sec']:.3f}s, n={s['games']}")
        print("\n  Pairwise Wilcoxon:")
        for m1, m2 in combinations(["minimax", "alpha_beta", "mcts", "mcts_prior"], 2):
            r = pairwise_wilcoxon(exp1_games, m1, m2)
            if r:
                print(f"  {m1} vs {m2}: d={r['delta']:+.1%}, W={r['W']:.0f}, "
                      f"p={r['p']:.4f}{sig(r['p'])}, h={r['h']:.2f} ({interpret_h(r['h'])})")
    else:
        print("  WARNING: File not found!")
        print(f"    details: {p1_details}")
        print(f"    summary: {p1_summary}")
        exp1_games = []
        exp1_sum = {}

    # =========================================================================
    # Exp 2: mcts_value_net_compare (TorchVN prior + TorchVN rollout)
    # =========================================================================
    print("\n\n" + "=" * 90)
    print("[DATA 2] mcts_value_net_compare (TorchVN prior via --gpu, TorchVN rollout)")
    print("Config: p~0.40, depth=3, sims=200, n=20")
    print("=" * 90)

    p2_details = _find_file("details.jsonl", "mcts_value_net_compare")
    p2_summary = _find_file("summary.json", "mcts_value_net_compare")

    if p2_details and p2_summary:
        exp2_games = load_details(p2_details)
        exp2_sum = load_summary(p2_summary)
        print(f"  Found: {p2_details}")
        print("\n  Method Summary:")
        for m in ["minimax", "alpha_beta", "mcts", "mcts_prior", "mcts_value_net"]:
            if m in exp2_sum:
                s = exp2_sum[m]
                p, ci_lo, ci_hi = wilson_ci(s["defender_wins"], s["games"])
                print(f"  {m:15s}: DWR={s['defender_win_rate']:.1%} "
                      f"[{ci_lo:.1%},{ci_hi:.1%}], time={s['avg_decision_sec']:.3f}s, n={s['games']}")
        print("\n  Pairwise Wilcoxon:")
        for m1, m2 in combinations(["minimax", "alpha_beta", "mcts", "mcts_prior", "mcts_value_net"], 2):
            r = pairwise_wilcoxon(exp2_games, m1, m2)
            if r:
                print(f"  {m1} vs {m2}: d={r['delta']:+.1%}, W={r['W']:.0f}, "
                      f"p={r['p']:.4f}{sig(r['p'])}, h={r['h']:.2f} ({interpret_h(r['h'])})")
    else:
        print("  WARNING: File not found!")
        print(f"    details: {p2_details}")
        print(f"    summary: {p2_summary}")
        exp2_games = []
        exp2_sum = {}

    # =========================================================================
    # Core comparison table
    # =========================================================================
    print("\n\n" + "=" * 90)
    print("[CORE COMPARISON] Prior Types at Similar Configs (p~0.40-0.41)")
    print("=" * 90)

    rows = []
    if "mcts" in exp1_sum:
        s = exp1_sum["mcts"]
        p, ci_lo, ci_hi = wilson_ci(s["defender_wins"], s["games"])
        rows.append(("mcts", "No prior (baseline)", s['defender_win_rate'], (ci_lo, ci_hi), s['avg_decision_sec'], "exp1"))
    if "mcts_prior" in exp1_sum:
        s = exp1_sum["mcts_prior"]
        p, ci_lo, ci_hi = wilson_ci(s["defender_wins"], s["games"])
        rows.append(("mcts_prior", "Heuristic prior", s['defender_win_rate'], (ci_lo, ci_hi), s['avg_decision_sec'], "exp1"))
    if "mcts" in exp2_sum:
        s = exp2_sum["mcts"]
        p, ci_lo, ci_hi = wilson_ci(s["defender_wins"], s["games"])
        rows.append(("mcts", "No prior (baseline)", s['defender_win_rate'], (ci_lo, ci_hi), s['avg_decision_sec'], "exp2"))
    if "mcts_prior" in exp2_sum:
        s = exp2_sum["mcts_prior"]
        p, ci_lo, ci_hi = wilson_ci(s["defender_wins"], s["games"])
        rows.append(("mcts_prior", "TorchValueNet prior (--gpu)", s['defender_win_rate'], (ci_lo, ci_hi), s['avg_decision_sec'], "exp2"))
    if "mcts_value_net" in exp2_sum:
        s = exp2_sum["mcts_value_net"]
        p, ci_lo, ci_hi = wilson_ci(s["defender_wins"], s["games"])
        rows.append(("mcts_value_net", "ValueNet as rollout", s['defender_win_rate'], (ci_lo, ci_hi), s['avg_decision_sec'], "exp2"))

    print(f"\n  {'Method':15s} {'Prior Type':24s} {'DWR':>6s} {'95% CI':>14s} {'Time/s':>8s} {'Source':>6s}")
    print("  " + "-" * 80)
    for method, prior, dwr, ci, t, src in rows:
        print(f"  {method:15s} {prior:24s} {dwr:6.1%} [{ci[0]:.1%},{ci[1]:.1%}] {t:8.3f}s {src:>6s}")

    # =========================================================================
    # Key pairwise tests
    # =========================================================================
    print("\n\n" + "=" * 90)
    print("[KEY PAIRWISE TESTS] Within-experiment: prior vs mcts baseline")
    print("=" * 90)

    r1 = pairwise_wilcoxon(exp1_games, "mcts_prior", "mcts") if exp1_games else None
    r2 = pairwise_wilcoxon(exp2_games, "mcts_prior", "mcts") if exp2_games else None
    r3 = pairwise_wilcoxon(exp2_games, "mcts_value_net", "mcts") if exp2_games else None

    tests = [
        ("Heuristic prior (exp1: balance_calibrated_d3s200, no --gpu)", r1),
        ("TorchVN prior (exp2: mcts_value_net_compare, --gpu)", r2),
        ("ValueNet as rollout (exp2: mcts_value_net_compare)", r3),
    ]

    for label, r in tests:
        if r:
            sign = "+" if r['delta'] > 0 else ""
            direction = "IMPROVES" if r['delta'] > 0 else "HARMS"
            print(f"\n  {label}:")
            print(f"    mcts_prior vs mcts: DWR delta = {sign}{r['delta']:.1%}")
            print(f"    Wilcoxon W={r['W']:.0f}, p={r['p']:.4f}{sig(r['p'])}, "
                  f"h={r['h']:.2f} ({interpret_h(r['h'])})")
            print(f"    --> {direction} defender win rate by {abs(r['delta']):.1%}")

    # =========================================================================
    # Sims sweep
    # =========================================================================
    print("\n\n" + "=" * 90)
    print("[SIMS SWEEP] ValueNet as rollout across simulation counts (p=0.40)")
    print("=" * 90)
    print(f"\n  {'sims':>6s} {'MCTS DWR':>10s} {'VN DWR':>10s} {'Delta':>8s} {'Conclusion'}")
    print("  " + "-" * 60)

    sims_data = defaultdict(dict)
    for sims in ["100", "200", "400", "800", "1600"]:
        for method in ["mcts", "mcts_value_net"]:
            p = _find_file2("details.jsonl", f"sims{sims}", "p040")
            if p and p.exists():
                games = load_details(p)
                wins = [defender_win(g) for g in games if g.get("method") == method]
                if wins:
                    n_ok, n_tot = sum(wins), len(wins)
                    p_val, ci_lo, ci_hi = wilson_ci(n_ok, n_tot)
                    sims_data[sims][method] = (n_ok / n_tot, p_val)

    for sims in sorted(sims_data.keys(), key=lambda x: int(x)):
        m_row = sims_data[sims].get("mcts")
        v_row = sims_data[sims].get("mcts_value_net")
        if m_row and v_row:
            m_dwr, v_dwr = m_row[0], v_row[0]
            delta = v_dwr - m_dwr
            if delta > 0.05:
                interp = "VN BENEFICIAL"
            elif delta < -0.05:
                interp = "VN HARMFUL"
            else:
                interp = "No significant diff"
            print(f"  {sims:>6s} {m_dwr:>10.1%} {v_dwr:>10.1%} {delta:>+8.1%} {interp}")

    # =========================================================================
    # Conclusions
    # =========================================================================
    print("\n\n" + "=" * 90)
    print("[CONCLUSIONS]")
    print("=" * 90)

    conclusions = []
    if r1:
        d = r1["delta"]
        p = r1["p"]
        conclusions.append(
            f"F1: Heuristic prior: delta={d:+.1%}, p={p:.4f}{sig(p)} -> "
            f"{'HARMS' if d < 0 else 'IMPROVES'} DWR by {abs(d):.1%}"
        )
    if r2:
        d = r2["delta"]
        p = r2["p"]
        conclusions.append(
            f"F2: TorchVN prior (--gpu): delta={d:+.1%}, p={p:.4f}{sig(p)} -> "
            f"{'HARMS' if d < 0 else 'IMPROVES'} DWR by {abs(d):.1%}"
        )
    if r3:
        d = r3["delta"]
        p = r3["p"]
        conclusions.append(
            f"F3: ValueNet as rollout: delta={d:+.1%}, p={p:.4f}{sig(p)} -> "
            f"{'HARMS' if d < 0 else 'IMPROVES'} DWR by {abs(d):.1%}"
        )

    for c in conclusions:
        print(f"  {c}")

    if r2 and r3:
        print(f"\n  KEY INSIGHT:")
        print(f"    TorchVN prior (mcts_prior) delta: {r2['delta']:+.1%}")
        print(f"    TorchVN rollout (mcts_value_net) delta: {r3['delta']:+.1%}")
        diff = r3['delta'] - r2['delta']
        print(f"    Rollout - Prior = {diff:+.1%}")
        if diff > 0:
            print(f"    --> ValueNet as ROLLOUT is {diff:.1%}pp MORE effective than as PRIOR")
        else:
            print(f"    --> ValueNet as PRIOR is {abs(diff):.1%}pp MORE effective than as ROLLOUT")

    if r1 and r2:
        h_diff = r1['delta'] - r2['delta']
        print(f"\n  Heuristic vs TorchVN prior: {h_diff:+.1%}")
        if h_diff > 0:
            print(f"    --> Heuristic prior is {h_diff:.1%}pp BETTER than TorchVN prior")
        else:
            print(f"    --> TorchVN prior is {abs(h_diff):.1%}pp BETTER than Heuristic prior")

    print("\n" + "=" * 90)


if __name__ == "__main__":
    main()
