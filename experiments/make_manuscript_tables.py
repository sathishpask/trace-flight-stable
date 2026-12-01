# -*- coding: utf-8 -*-
"""Regenerate every manuscript results table from saved result files.

Usage:
    python -m experiments.make_manuscript_tables [results_dir]

Prints LaTeX table bodies (rows only) plus the scalar values quoted in the
text, so manuscript numbers are never typed by hand.  Running it on the
submitted-version snapshot reproduces the submitted tables, which validates
the definitions used here.
"""

import os
import sys

import numpy as np
import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MECH_ORDER = ["B1", "B2", "B3", "B4", "B5", "A1", "A2", "A3"]
MECH_LABEL = {
    "B1": "B1 Default QUIC",
    "B2": "B2 Fixed 2,400-byte Initial",
    "B3": "B3 Fixed 3,600-byte Initial",
    "B4": "B4 Retry",
    "B5": "B5 Duplicate-all",
    "A1": "A1 Adaptive padding",
    "A2": "A2 Scheduler only",
    "A3": r"A3 Full \tf{}",
}
PROFILE_LABEL = {
    "P0": "P0 Classical P-256",
    "P1": "P1 Hybrid P-256 + ML-KEM-768",
    "P2": "P2 ML-KEM-768 + ML-DSA-44",
    "P3": "P3 ML-KEM-1024 + ML-DSA-65",
}
LOSS_BINS = [(-1, 0.005, r"$\leq$0.5\%"), (0.005, 0.01, r"0.5--1\%"), (0.01, 0.02, r"1--2\%"),
             (0.02, 0.05, r"2--5\%"), (0.05, 9, r"$>$5\%")]
RTT_BINS = [(-1, 30, r"$\leq$30 ms"), (30, 60, "30--60 ms"), (60, 100, "60--100 ms"),
            (100, 200, "100--200 ms"), (200, 1e9, r"$>$200 ms")]
PAIRED_ORDER = ["A1_vs_B1", "A2_vs_B1", "A3_vs_B1", "B2_vs_B1", "B3_vs_B1", "B4_vs_B1",
                "B5_vs_B1", "A3_vs_A1", "A3_vs_A2", "A1_vs_B3"]


def _bool(s):
    return s.astype(str).str.lower().isin(["true", "1", "yes"])


def load(results_dir):
    df = pd.read_csv(os.path.join(results_dir, "pq_flighttrace.csv"))
    df["deadline_met"] = _bool(df["deadline_met"])
    df["eventually_completed"] = _bool(df["eventually_completed"])
    return df


def _succ_lat(sub):
    lat = sub.loc[sub["deadline_met"], "completion_time_ms"]
    return lat.median(), lat.quantile(0.99)


def overall(df):
    print("% --- tab:overall ---")
    for m in MECH_ORDER:
        s = df[df.mechanism == m]
        med, p99 = _succ_lat(s)
        print(f"{MECH_LABEL[m]} & {100*s.deadline_met.mean():.3f} & {100*s.eventually_completed.mean():.3f} & "
              f"{med:.2f} & {p99:.2f} & {s.actual_padding_wire_bytes.mean():.1f} & "
              f"{s.duplicate_wire_bytes.mean():.1f} \\\\")


def paired(results_dir):
    print("% --- tab:paired (row-level CI | path-cluster CI, cluster p) ---")
    st = pd.read_csv(os.path.join(results_dir, "statistical_comparisons.csv")).set_index("comparison")
    for c in PAIRED_ORDER:
        if c not in st.index:
            continue
        r = st.loc[c]
        a, b = c.split("_vs_")
        line = (f"{a} vs {b} & {100*r.dcr_baseline:.3f} & {100*r.dcr_mechanism:.3f} & "
                f"{100*r.dcr_difference:.3f} & [{100*r.dcr_bootstrap_ci_low:.3f}, {100*r.dcr_bootstrap_ci_high:.3f}]")
        if "dcr_cluster_ci_low" in r.index:
            line += (f" & [{100*r.dcr_cluster_ci_low:.3f}, {100*r.dcr_cluster_ci_high:.3f}]"
                     f" & {r.dcr_cluster_bootstrap_p:.4f}")
        print(line + r" \\")


def deadline_sens(results_dir):
    print("% --- tab:deadline_sensitivity ---")
    path = os.path.join(results_dir, "deadline_sensitivity.csv")
    d = pd.read_csv(path)
    print("% columns:", list(d.columns))
    print(d.to_string(index=False))


def profile_dcr(df):
    print("% --- tab:profile_dcr ---")
    t = df.groupby(["profile_id", "mechanism"]).deadline_met.mean().unstack() * 100
    for p in ["P0", "P1", "P2", "P3"]:
        print(PROFILE_LABEL[p] + " & " + " & ".join(f"{t.loc[p, m]:.2f}" for m in MECH_ORDER) + r" \\")


def p2(df):
    print("% --- tab:p2 ---")
    d = df[df.profile_id == "P2"]
    for m in MECH_ORDER:
        s = d[d.mechanism == m]
        med, p99 = _succ_lat(s)
        print(f"{MECH_LABEL[m]} & {100*s.deadline_met.mean():.2f} & {med:.2f} & {p99:.2f} & "
              f"{s.actual_padding_wire_bytes.mean():.1f} & {s.duplicate_wire_bytes.mean():.1f} & "
              f"{s.amplification_blocked_time_ms.mean():.2f} \\\\")


def _binned(df, col, bins, mechs, cell):
    for lo, hi, label in bins:
        s = df[(df[col] > lo) & (df[col] <= hi)]
        print(label + " & " + " & ".join(cell(s[s.mechanism == m]) for m in mechs) + r" \\")


def sensitivity(df):
    print("% --- tab:loss_sensitivity ---")
    _binned(df, "loss_rate", LOSS_BINS, ["B1", "B3", "B5", "A1", "A3"],
            lambda s: f"{100*s.deadline_met.mean():.2f} ({s.amplification_blocked_time_ms.mean():.1f})")
    print("% --- tab:rtt_sensitivity (median completion time over eventually-completed rows) ---")

    def rtt_cell(s):
        return f"{100*s.deadline_met.mean():.2f} ({s.completion_time_ms.median():.1f})"
    _binned(df, "rtt_median_ms", RTT_BINS, ["B1", "B3", "A1", "A3"], rtt_cell)


def padding_overhead(df):
    print("% --- padding text (A1 mean actual padding by profile) ---")
    a1 = df[df.mechanism == "A1"]
    print(a1.groupby("profile_id").actual_padding_wire_bytes.mean().round(1).to_dict(),
          "aggregate initial flight:", round(a1.actual_client_initial_wire_bytes.mean(), 1))
    print("% --- tab:overhead ---")
    for m in MECH_ORDER:
        s = df[df.mechanism == m]
        print(f"{MECH_LABEL[m]} & {s.total_transmitted_wire_bytes.mean():.1f} & "
              f"{s.retransmitted_wire_bytes.mean():.1f} & {s.original_server_datagrams.mean():.2f} & "
              f"{s.client_initial_datagrams.mean():.2f} & {s.ack_datagrams.mean():.2f} & "
              f"{s.amplification_blocked_time_ms.mean():.2f} \\\\")


def cfb(results_dir):
    print("% --- tab:cfb_summary ---")
    path = os.path.join(results_dir, "cfb_cache_full.csv")
    if not os.path.exists(path):
        print("% cfb_cache_full.csv missing")
        return
    c = pd.read_csv(path)
    c["cfb_feasible"] = _bool(c["cfb_feasible"])
    print(f"% records {len(c)}, feasible {int(c.cfb_feasible.sum())}, infeasible {int((~c.cfb_feasible).sum())}")
    for p, s in c.groupby("profile_id"):
        b = pd.to_numeric(s.cfb_bytes, errors="coerce")
        print(f"{p} & {100*s.cfb_feasible.mean():.1f} & {b.median():.0f} & {b.quantile(0.1):.0f} & "
              f"{b.quantile(0.9):.0f} & {s.predicted_probability.mean():.3f} & {s.wilson_lower_bound.mean():.3f} \\\\")


def safety(df):
    print("% --- tab:safety ---")
    for col in ["amp_violations", "cwnd_violations", "initial_datagram_min_size_violations",
                "initial_datagram_mtu_violations"]:
        print(col, int(df[col].sum()))
    print("duplicate keys", int(df.duplicated(["path_id", "profile_id", "mechanism", "simulation_seed"]).sum()))
    print("rows", len(df))


def main():
    results_dir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BASE_DIR, "results")
    df = load(results_dir)
    overall(df)
    paired(results_dir)
    deadline_sens(results_dir)
    profile_dcr(df)
    p2(df)
    sensitivity(df)
    padding_overhead(df)
    cfb(results_dir)
    safety(df)


if __name__ == "__main__":
    main()
