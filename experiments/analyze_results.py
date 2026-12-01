# -*- coding: utf-8 -*-
"""Paired statistical comparisons from saved TRACE-FLIGHT results."""

import csv
import math
import os
import sys

import numpy as np
import pandas as pd

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RESULTS_PATH = os.path.join(BASE_DIR, "results", "pq_flighttrace.csv")
OUT_PATH = os.path.join(BASE_DIR, "results", "statistical_comparisons.csv")


def _bool_series(series):
    return series.astype(str).str.lower().isin(["true", "1", "yes"])


def _bootstrap_ci(values, reps=1000, seed=12345):
    arr = np.asarray(values, dtype=float)
    if len(arr) == 0:
        return (math.nan, math.nan)
    rng = np.random.default_rng(seed)
    means = [rng.choice(arr, size=len(arr), replace=True).mean() for _ in range(reps)]
    return (float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5)))


def _cluster_bootstrap(values, clusters, reps=2000, seed=12345):
    """Path-cluster bootstrap for a mean paired difference.

    All rows generated from one synthetic path (profiles x seeds) are
    resampled together, so the interval accounts for within-path correlation.
    Returns (ci_low, ci_high, two_sided_p) where p is the bootstrap
    probability mass on the far side of zero, doubled.
    """
    g = pd.DataFrame({"c": np.asarray(clusters), "v": np.asarray(values, dtype=float)})
    agg = g.groupby("c")["v"].agg(["sum", "count"])
    sums, counts = agg["sum"].to_numpy(), agg["count"].to_numpy()
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(agg), size=(reps, len(agg)))
    boot = sums[idx].sum(axis=1) / counts[idx].sum(axis=1)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    p = 2.0 * min((boot <= 0).mean(), (boot >= 0).mean())
    return float(lo), float(hi), float(min(1.0, p))


def _mcnemar(success_a, success_b):
    a = np.asarray(success_a, dtype=bool)
    b = np.asarray(success_b, dtype=bool)
    b01 = int((~a & b).sum())
    b10 = int((a & ~b).sum())
    n = b01 + b10
    if n == 0:
        return b01, b10, 1.0
    z = (abs(b01 - b10) - 1) / math.sqrt(n)
    p = math.erfc(abs(z) / math.sqrt(2))
    return b01, b10, float(max(0.0, min(1.0, p)))


def _wilcoxon_rank_biserial(base_lat, mech_lat):
    diffs = np.asarray(mech_lat, dtype=float) - np.asarray(base_lat, dtype=float)
    diffs = diffs[np.isfinite(diffs)]
    diffs = diffs[diffs != 0]
    n = len(diffs)
    if n == 0:
        return n, math.nan, math.nan, math.nan
    order = np.argsort(np.abs(diffs))
    ranks = np.empty(n, dtype=float)
    ranks[order] = np.arange(1, n + 1)
    w_pos = float(ranks[diffs > 0].sum())
    w_neg = float(ranks[diffs < 0].sum())
    total = n * (n + 1) / 2
    rank_biserial = (w_pos - w_neg) / total
    mean = total / 2
    var = n * (n + 1) * (2 * n + 1) / 24
    z = (min(w_pos, w_neg) - mean) / math.sqrt(var) if var > 0 else 0.0
    p = math.erfc(abs(z) / math.sqrt(2))
    return n, float(diffs.mean()), float(p), float(rank_biserial)


def _paired_comparison(df, baseline, mechanism, label):
    key = ["path_id", "profile_id", "simulation_seed"]
    left = df[df["mechanism"] == baseline].set_index(key)
    right = df[df["mechanism"] == mechanism].set_index(key)
    joined = left.add_prefix("base_").join(right.add_prefix("mech_"), how="inner")
    if joined.empty:
        return None

    base_success = joined["base_deadline_met"].astype(bool)
    mech_success = joined["mech_deadline_met"].astype(bool)
    diff = mech_success.astype(int) - base_success.astype(int)
    ci_low, ci_high = _bootstrap_ci(diff.values)
    path_ids = joined.index.get_level_values("path_id")
    cl_low, cl_high, cl_p = _cluster_bootstrap(diff.values, path_ids)
    b01, b10, mcnemar_p = _mcnemar(base_success.values, mech_success.values)

    paired_success = joined[base_success & mech_success]
    n_lat, latency_diff, wilcoxon_p, rank_biserial = _wilcoxon_rank_biserial(
        paired_success["base_completion_time_ms"],
        paired_success["mech_completion_time_ms"],
    )

    return {
        "comparison": label,
        "baseline": baseline,
        "mechanism": mechanism,
        "paired_rows": len(joined),
        "dcr_baseline": float(base_success.mean()),
        "dcr_mechanism": float(mech_success.mean()),
        "dcr_difference": float(diff.mean()),
        "dcr_bootstrap_ci_low": ci_low,
        "dcr_bootstrap_ci_high": ci_high,
        "dcr_cluster_ci_low": cl_low,
        "dcr_cluster_ci_high": cl_high,
        "dcr_cluster_bootstrap_p": cl_p,
        "n_path_clusters": int(len(set(path_ids))),
        "mcnemar_b01_baseline_fail_mechanism_success": b01,
        "mcnemar_b10_baseline_success_mechanism_fail": b10,
        "mcnemar_p_value": mcnemar_p,
        "paired_latency_success_rows": n_lat,
        "conditional_latency_difference_ms": latency_diff,
        "wilcoxon_p_value": wilcoxon_p,
        "rank_biserial_effect": rank_biserial,
        "padding_wire_difference": float((joined["mech_actual_padding_wire_bytes"] - joined["base_actual_padding_wire_bytes"]).mean()),
        "duplicate_wire_difference": float((joined["mech_duplicate_wire_bytes"] - joined["base_duplicate_wire_bytes"]).mean()),
        "retransmitted_wire_difference": float((joined["mech_retransmitted_wire_bytes"] - joined["base_retransmitted_wire_bytes"]).mean()),
        "pto_difference": float((joined["mech_pto_count"] - joined["base_pto_count"]).mean()),
    }


def main():
    if not os.path.exists(RESULTS_PATH):
        print(f"[ERROR] Missing full results: {RESULTS_PATH}")
        sys.exit(1)
    df = pd.read_csv(RESULTS_PATH)
    df["deadline_met"] = _bool_series(df["deadline_met"])
    df["completion_time_ms"] = pd.to_numeric(df["completion_time_ms"], errors="coerce")
    numeric_cols = [
        "actual_padding_wire_bytes",
        "padding_wire_bytes",
        "duplicate_wire_bytes",
        "retransmitted_wire_bytes",
        "pto_count",
    ]
    if "actual_padding_wire_bytes" not in df.columns and "padding_wire_bytes" in df.columns:
        df["actual_padding_wire_bytes"] = df["padding_wire_bytes"]
    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)

    rows = []
    for mechanism in sorted(m for m in df["mechanism"].unique() if m != "B1"):
        row = _paired_comparison(df, "B1", mechanism, f"{mechanism}_vs_B1")
        if row:
            rows.append(row)

    component_pairs = [
        ("A1", "A3", "A3_vs_A1"),
        ("A2", "A3", "A3_vs_A2"),
        ("B3", "A1", "A1_vs_B3"),
    ]
    existing = {(r["baseline"], r["mechanism"], r["comparison"]) for r in rows}
    for baseline, mechanism, label in component_pairs:
        row = _paired_comparison(df, baseline, mechanism, label)
        if row and (row["baseline"], row["mechanism"], row["comparison"]) not in existing:
            rows.append(row)

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["comparison"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"[INFO] Statistical comparisons saved to {OUT_PATH}")


if __name__ == "__main__":
    main()
