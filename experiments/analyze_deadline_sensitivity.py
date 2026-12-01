# -*- coding: utf-8 -*-
"""Counterfactual deadline-threshold sensitivity from saved full-sweep rows."""

import csv
import math
import os
import sys

import numpy as np
import pandas as pd

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from experiments.analyze_results import _cluster_bootstrap  # path-cluster CI (R1.7)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RESULTS_PATH = os.path.join(BASE_DIR, "results", "pq_flighttrace.csv")
OUT_PATH = os.path.join(BASE_DIR, "results", "deadline_sensitivity.csv")

DEADLINES_MS = [150, 200, 250, 300, 350, 500]
MECHANISMS = ["B1", "B3", "A1", "A3"]


def _bool_series(series):
    return series.astype(str).str.lower().isin(["true", "1", "yes"])


def _bootstrap_ci(values, reps=1000, seed=24680):
    arr = np.asarray(values, dtype=float)
    if len(arr) == 0:
        return (math.nan, math.nan)
    rng = np.random.default_rng(seed)
    means = [rng.choice(arr, size=len(arr), replace=True).mean() for _ in range(reps)]
    return (float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5)))


def _success_at(row_group, deadline_ms):
    completed = row_group["eventually_completed"].to_numpy(dtype=bool)
    completion = row_group["completion_time_ms"].to_numpy(dtype=float)
    return completed & np.isfinite(completion) & (completion <= deadline_ms)


def main():
    if not os.path.exists(RESULTS_PATH):
        print(f"[ERROR] Missing full results: {RESULTS_PATH}")
        sys.exit(1)

    df = pd.read_csv(RESULTS_PATH)
    df["eventually_completed"] = _bool_series(df["eventually_completed"])
    df["completion_time_ms"] = pd.to_numeric(df["completion_time_ms"], errors="coerce")
    key = ["path_id", "profile_id", "simulation_seed"]

    rows = []
    for deadline in DEADLINES_MS:
        by_mech = {}
        for mechanism in MECHANISMS:
            part = df[df["mechanism"] == mechanism].set_index(key).sort_index()
            success = _success_at(part, deadline)
            by_mech[mechanism] = pd.Series(success, index=part.index, name=mechanism)
            rows.append({
                "deadline_ms": deadline,
                "metric": "dcr",
                "mechanism": mechanism,
                "value": float(success.mean()),
                "ci_low": "",
                "ci_high": "",
                "paired_rows": len(success),
            })

        for baseline, mechanism, label in [
            ("B1", "A1", "A1_vs_B1"),
            ("B1", "A3", "A3_vs_B1"),
            ("A1", "A3", "A3_vs_A1"),
            ("B3", "A1", "A1_vs_B3"),
        ]:
            joined = pd.concat([by_mech[baseline], by_mech[mechanism]], axis=1, join="inner")
            diff = joined[mechanism].astype(int) - joined[baseline].astype(int)
            ci_low, ci_high, _ = _cluster_bootstrap(
                diff.to_numpy(dtype=float), joined.index.get_level_values("path_id"))
            rows.append({
                "deadline_ms": deadline,
                "metric": "paired_dcr_difference",
                "mechanism": label,
                "value": float(diff.mean()),
                "ci_low": ci_low,
                "ci_high": ci_high,
                "paired_rows": len(diff),
            })

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"[INFO] Deadline sensitivity saved to {OUT_PATH}")


if __name__ == "__main__":
    main()
