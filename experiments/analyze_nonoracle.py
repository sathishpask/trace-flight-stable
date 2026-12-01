# -*- coding: utf-8 -*-
"""Paired analysis of the non-oracle padding study (revision, R1.2 / R2.3).

Differences are paired on (path_id, profile_id, simulation_seed).  Confidence
intervals use a path-cluster bootstrap: whole paths are resampled with
replacement, so the 4 profiles x 20 seeds generated from one synthetic path
stay together (addresses R1.7).

Usage:
    python -m experiments.analyze_nonoracle        # main sweep + nonoracle_padding.csv
    python -m experiments.analyze_nonoracle --ch   # realistic ClientHello:
                                                   # nonoracle_realistic_ch.csv
                                                   # (from run_nonoracle --realistic-ch)
"""

import os
import sys

import numpy as np
import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RESULTS_DIR = os.path.join(BASE_DIR, "results")
KEY = ["path_id", "profile_id", "simulation_seed"]
REFERENCES = ["A1", "B1", "B3"]
ORDER = ["B1", "B2", "B3", "A1", "A3", "N-err-50", "N-err-25", "N-err-10", "N-err+0",
         "N-err+10", "N-err+25", "N-err+50", "N-worst"]
CACHE_HIT_RATES = [0.50, 0.80, 0.95]
REPS = 2000


def _bool(s):
    return s.astype(str).str.lower().isin(["true", "1", "yes"])


def load(ch):
    if ch:
        df = pd.read_csv(os.path.join(RESULTS_DIR, "nonoracle_realistic_ch.csv"))
    else:
        main = pd.read_csv(os.path.join(RESULTS_DIR, "pq_flighttrace.csv"))
        main["variant"] = main["mechanism"]
        df = pd.concat([main, pd.read_csv(os.path.join(RESULTS_DIR, "nonoracle_padding.csv"))],
                       ignore_index=True)
    df["deadline_met"] = _bool(df["deadline_met"]).astype(float)
    return df[df["variant"].isin(ORDER)]


def cluster_ci(diff_by_row, path_ids, reps=REPS, seed=12345):
    # Same seed and resampling scheme as analyze_results._cluster_bootstrap,
    # so a contrast reported by both scripts gets identical intervals.
    """Path-cluster bootstrap CI (percentage points) for a mean paired difference."""
    g = pd.DataFrame({"p": path_ids, "d": diff_by_row}).groupby("p")["d"].agg(["sum", "count"])
    sums, counts = g["sum"].to_numpy(), g["count"].to_numpy()
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(g), size=(reps, len(g)))
    boot = sums[idx].sum(axis=1) / counts[idx].sum(axis=1)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return 100 * lo, 100 * hi


def summarize(df):
    wide = df.pivot_table(index=KEY, columns="variant", values="deadline_met").reset_index()
    rows = []
    for v in ORDER:
        sub = df[df["variant"] == v]
        rec = {
            "variant": v,
            "dcr_pct": 100 * sub["deadline_met"].mean(),
            "mean_client_initial_wire_bytes": sub["actual_client_initial_wire_bytes"].mean(),
            "mean_amp_blocked_ms": sub["amplification_blocked_time_ms"].mean(),
        }
        for p, s in sub.groupby("profile_id"):
            rec[f"dcr_{p}_pct"] = 100 * s["deadline_met"].mean()
        for ref in REFERENCES:
            if ref == v:
                continue
            d = (wide[v] - wide[ref]).to_numpy()
            lo, hi = cluster_ci(d, wide["path_id"].to_numpy())
            rec[f"diff_vs_{ref}_pp"] = 100 * d.mean()
            rec[f"diff_vs_{ref}_ci"] = f"[{lo:.3f}, {hi:.3f}]"
        rows.append(rec)
    return pd.DataFrame(rows), wide


def cache_mixture(wide):
    """Expected DCR when a fraction h of connections hits a correct cache entry
    (oracle A1 behaviour) and the rest fall back to a cold-start rule."""
    rows = []
    for cold in ["B1", "N-worst"]:
        for h in CACHE_HIT_RATES:
            mix = h * wide["A1"] + (1 - h) * wide[cold]
            d = (mix - wide["B1"]).to_numpy()
            lo, hi = cluster_ci(d, wide["path_id"].to_numpy())
            rows.append({"cold_start": cold, "cache_hit_rate": h, "dcr_pct": 100 * mix.mean(),
                         "diff_vs_B1_pp": 100 * d.mean(), "diff_vs_B1_ci": f"[{lo:.3f}, {hi:.3f}]"})
    return pd.DataFrame(rows)


def main():
    ch = "--ch" in sys.argv[1:]
    tag = "_realistic_ch" if ch else ""
    df = load(ch)
    summary, wide = summarize(df)
    mix = cache_mixture(wide)
    summary.to_csv(os.path.join(RESULTS_DIR, f"nonoracle_summary{tag}.csv"), index=False)
    mix.to_csv(os.path.join(RESULTS_DIR, f"nonoracle_cache_mixture{tag}.csv"), index=False)
    pd.set_option("display.width", 250)
    cols = ["variant", "dcr_pct", "mean_client_initial_wire_bytes", "mean_amp_blocked_ms",
            "diff_vs_A1_pp", "diff_vs_A1_ci", "diff_vs_B3_pp", "diff_vs_B3_ci",
            "diff_vs_B1_pp", "diff_vs_B1_ci"]
    print(summary[cols].round(3).to_string(index=False))
    print()
    print(summary[["variant"] + [c for c in summary.columns if c.startswith("dcr_P")]].round(2).to_string(index=False))
    print()
    print(mix.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
