# -*- coding: utf-8 -*-
"""Run the TRACE-FLIGHT pilot gate."""

import csv
import json
import multiprocessing
import os
import random
import sys
import time

import pandas as pd

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from experiments.common import (
    DEADLINE_MS,
    MECHANISMS,
    RELIABILITY,
    REQUIRED_RESULT_FIELDS,
    get_config,
    has_baseline_hash_collision,
    precompute_cfb,
    run_one_simulation,
    write_baseline_hashes,
)
from traceflight.models import PROFILES

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(BASE_DIR)
DATASET_PATH = os.path.join(BASE_DIR, "dataset", "synthetic_paths.csv")
RESULTS_DIR = os.path.join(BASE_DIR, "results")
VALIDATION_DIR = os.path.join(ROOT_DIR, "validation")
PILOT_CSV_PATH = os.path.join(RESULTS_DIR, "pilot_results.csv")
CFB_CACHE_PATH = os.path.join(RESULTS_DIR, "cfb_cache_pilot.csv")
HASH_PATH = os.path.join(RESULTS_DIR, "baseline_config_hashes.csv")
REPORT_MD_PATH = os.path.join(VALIDATION_DIR, "validation_report.md")
REPORT_JSON_PATH = os.path.join(VALIDATION_DIR, "validation_report.json")

N_SEEDS = 20


def _run_args(args):
    return run_one_simulation(*args)


def _bool_series(series):
    return series.astype(str).str.lower().isin(["true", "1", "yes"])


def _latency_stats(df):
    lat = pd.to_numeric(df["completion_time_ms"], errors="coerce")
    if len(lat.dropna()) == 0:
        return {"median": None, "p95": None, "p99": None}
    return {
        "median": float(lat.median()),
        "p95": float(lat.quantile(0.95)),
        "p99": float(lat.quantile(0.99)),
    }


def validate_pilot(res_df, hash_rows, elapsed):
    res_df = res_df.copy()
    res_df["deadline_met"] = _bool_series(res_df["deadline_met"])
    res_df["eventually_completed"] = _bool_series(res_df["eventually_completed"])
    res_df["completion_time_ms"] = pd.to_numeric(res_df["completion_time_ms"], errors="coerce")
    res_df["deadline_ms"] = pd.to_numeric(res_df["deadline_ms"], errors="coerce")

    missing_fields = [f for f in REQUIRED_RESULT_FIELDS if f not in res_df.columns]
    duplicate_keys = int(res_df.duplicated(["path_id", "profile_id", "mechanism", "simulation_seed"]).sum())
    amp_violations = int(pd.to_numeric(res_df["amp_violations"], errors="coerce").fillna(0).sum())
    cwnd_violations = int(pd.to_numeric(res_df["cwnd_violations"], errors="coerce").fillna(0).sum())
    initial_datagram_min_size_violations = int(
        pd.to_numeric(res_df["initial_datagram_min_size_violations"], errors="coerce").fillna(0).sum()
    )
    initial_datagram_mtu_violations = int(
        pd.to_numeric(res_df["initial_datagram_mtu_violations"], errors="coerce").fillna(0).sum()
    )
    mtu_violations = initial_datagram_mtu_violations

    res_df["cfb_feasible"] = _bool_series(res_df["cfb_feasible"])
    res_df["cfb_wilson_lower_bound"] = pd.to_numeric(res_df["cfb_wilson_lower_bound"], errors="coerce")
    res_df["cfb_bytes"] = pd.to_numeric(res_df["cfb_bytes"], errors="coerce")
    cfb_boundary_violations = 0
    cfb_reliability_violations = 0
    cfb_infeasible_marking_violations = 0
    for _, row in res_df.iterrows():
        profile = PROFILES[row["profile_id"]]
        if row["cfb_feasible"]:
            if not (150 <= float(row["cfb_bytes"]) <= profile.total_bytes):
                cfb_boundary_violations += 1
            if float(row["cfb_wilson_lower_bound"]) < RELIABILITY:
                cfb_reliability_violations += 1
        elif not pd.isna(row["cfb_bytes"]):
            cfb_infeasible_marking_violations += 1
        if row["cfb_feasible"] and pd.isna(row["cfb_bytes"]):
            cfb_boundary_violations += 1

    deadline_time_violations = int(
        (res_df["deadline_met"] & (res_df["completion_time_ms"] > res_df["deadline_ms"])).sum()
    )
    deadline_completion_violations = int(
        (res_df["deadline_met"] & ~res_df["eventually_completed"]).sum()
    )

    duplicate_cap_violations = 0
    for _, row in res_df.iterrows():
        profile = PROFILES[row["profile_id"]]
        mtu = int(row["handshake_datagram_bytes"])
        cfg = get_config(row["mechanism"], profile.total_bytes, mtu)
        flight_packets = -(-profile.total_bytes // max(1, mtu - 60))
        flight_wire = profile.total_bytes + 60 * flight_packets
        if float(row["duplicate_wire_bytes"]) > cfg["redundancy_cap"] * flight_wire + 1e-9:
            duplicate_cap_violations += 1

    lossy = res_df[pd.to_numeric(res_df["loss_rate"], errors="coerce") > 0.0]
    stochastic_seed_variation_fails = 0
    for _, grp in lossy[lossy["mechanism"].isin(["B1", "A3"])].groupby(["path_id", "profile_id", "mechanism"]):
        observed = list(zip(
            grp["deadline_met"].astype(str),
            grp["completion_time_ms"].fillna(-1).round(6),
            pd.to_numeric(grp["pto_count"], errors="coerce").fillna(-1),
            pd.to_numeric(grp["duplicate_wire_bytes"], errors="coerce").fillna(-1),
        ))
        if len(observed) > 1 and len(set(observed)) <= 1:
            stochastic_seed_variation_fails += 1

    rng_state_before = random.getstate()
    sample = res_df.iloc[0]
    path_row = {
        "path_id": sample["path_id"],
        "rtt_median_ms": float(sample["rtt_median_ms"]),
        "rtt_p95_ms": float(sample["rtt_p95_ms"]),
        "jitter_ms": float(sample["jitter_ms"]),
        "loss_rate": float(sample["loss_rate"]),
        "loss_model": sample["loss_model"],
        "burst_loss_gb": float(sample["burst_loss_gb"]),
        "bandwidth_mbps": float(sample["bandwidth_mbps"]),
        "queue_capacity_bytes": float(sample["queue_capacity_bytes"]),
        "mtu_est_bytes": int(sample["mtu_est_bytes"]),
    }
    r1 = run_one_simulation(path_row, sample["profile_id"], sample["mechanism"], 7, None, 300000)
    r2 = run_one_simulation(path_row, sample["profile_id"], sample["mechanism"], 7, None, 300000)
    rng_state_after = random.getstate()
    reproducible_fields = [
        "eventually_completed", "deadline_met", "completion_time_ms", "pto_count",
        "duplicate_wire_bytes", "retransmitted_wire_bytes", "total_transmitted_wire_bytes",
    ]
    same_seed_repro_failures = 0 if all(str(r1[f]) == str(r2[f]) for f in reproducible_fields) else 1
    global_rng_contamination = 0 if rng_state_before == rng_state_after else 1

    hash_collision_count = 1 if has_baseline_hash_collision(hash_rows) else 0

    nullable_fields = {"completion_time_ms", "cfb_bytes"}
    required_nonnull = [f for f in REQUIRED_RESULT_FIELDS if f not in nullable_fields]
    missing_required_values = int(res_df[required_nonnull].isna().sum().sum()) if not missing_fields else -1
    deadline_success = res_df[res_df["deadline_met"]]
    eventual = res_df[res_df["eventually_completed"]]

    by_mechanism = {}
    requested_vs_actual_padding_summary = {}
    for mechanism in sorted(MECHANISMS):
        sub = res_df[res_df["mechanism"] == mechanism]
        deadline_sub = sub[sub["deadline_met"]]
        requested_mean = float(pd.to_numeric(sub["requested_padding_wire_bytes"], errors="coerce").mean())
        actual_mean = float(pd.to_numeric(sub["actual_padding_wire_bytes"], errors="coerce").mean())
        required_mean = float(pd.to_numeric(sub["required_client_wire_bytes"], errors="coerce").mean())
        actual_initial_mean = float(pd.to_numeric(sub["actual_client_initial_wire_bytes"], errors="coerce").mean())
        requested_vs_actual_padding_summary[mechanism] = {
            "label": MECHANISMS[mechanism],
            "required_client_wire_mean": required_mean,
            "actual_client_initial_wire_mean": actual_initial_mean,
            "requested_padding_wire_mean": requested_mean,
            "actual_padding_wire_mean": actual_mean,
        }
        by_mechanism[mechanism] = {
            "label": MECHANISMS[mechanism],
            "dcr": float(sub["deadline_met"].mean()),
            "eventual_completion_rate": float(sub["eventually_completed"].mean()),
            "deadline_success_latency": _latency_stats(deadline_sub),
            "queue_drops": int(pd.to_numeric(sub["queue_drops"], errors="coerce").fillna(0).sum()),
            "padding_wire_mean": float(pd.to_numeric(sub["padding_wire_bytes"], errors="coerce").mean()),
            "requested_padding_wire_mean": requested_mean,
            "actual_padding_wire_mean": actual_mean,
            "duplicate_wire_mean": float(pd.to_numeric(sub["duplicate_wire_bytes"], errors="coerce").mean()),
            "pto_mean": float(pd.to_numeric(sub["pto_count"], errors="coerce").mean()),
        }

    report = {
        "status": "PASSED",
        "total_pilot_rows": int(len(res_df)),
        "elapsed_seconds": float(elapsed),
        "pytest_failures": None,
        "mtu_violations": mtu_violations,
        "initial_datagram_min_size_violations": initial_datagram_min_size_violations,
        "initial_datagram_mtu_violations": initial_datagram_mtu_violations,
        "amp_violations": amp_violations,
        "cwnd_violations": cwnd_violations,
        "duplicate_cap_violations": duplicate_cap_violations,
        "cfb_boundary_violations": cfb_boundary_violations,
        "cfb_reliability_violations": cfb_reliability_violations,
        "cfb_infeasible_marking_violations": cfb_infeasible_marking_violations,
        "baseline_hash_collisions": hash_collision_count,
        "missing_csv_fields": missing_fields,
        "missing_required_values": missing_required_values,
        "duplicate_primary_keys": duplicate_keys,
        "same_seed_reproducibility_failures": same_seed_repro_failures,
        "different_seed_diversity_failures": stochastic_seed_variation_fails,
        "global_rng_contamination": global_rng_contamination,
        "deadline_met_completion_time_violations": deadline_time_violations,
        "deadline_met_eventual_completion_violations": deadline_completion_violations,
        "dcr": float(res_df["deadline_met"].mean()),
        "eventual_completion_rate": float(res_df["eventually_completed"].mean()),
        "deadline_success_latency": _latency_stats(deadline_success),
        "eventual_completion_latency": _latency_stats(eventual),
        "queue_drops_by_mechanism": {
            m: by_mechanism[m]["queue_drops"] for m in by_mechanism
        },
        "retry_completion_statistics": by_mechanism.get("B4", {}),
        "requested_vs_actual_padding_summary": requested_vs_actual_padding_summary,
        "by_mechanism": by_mechanism,
        "scheduler_effect_controlled": {
            "A2_minus_B1_dcr": by_mechanism["A2"]["dcr"] - by_mechanism["B1"]["dcr"],
        },
        "redundancy_effect_controlled": {
            "A3_minus_A1_dcr": by_mechanism["A3"]["dcr"] - by_mechanism["A1"]["dcr"],
        },
    }

    abort_fields = [
        amp_violations,
        cwnd_violations,
        mtu_violations,
        initial_datagram_min_size_violations,
        initial_datagram_mtu_violations,
        cfb_boundary_violations,
        cfb_reliability_violations,
        cfb_infeasible_marking_violations,
        hash_collision_count,
        duplicate_keys,
        same_seed_repro_failures,
        stochastic_seed_variation_fails,
        global_rng_contamination,
        deadline_time_violations,
        deadline_completion_violations,
        duplicate_cap_violations,
    ]
    if missing_fields or missing_required_values != 0 or any(x != 0 for x in abort_fields):
        report["status"] = "FAILED"
    return report


def write_report(report):
    with open(REPORT_JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    lines = [
        "# Validation Report: TRACE-FLIGHT Pilot",
        "",
        f"Status: **{report['status']}**",
        f"Total pilot rows: {report['total_pilot_rows']}",
        f"DCR: {report['dcr']:.4f}",
        f"Eventual completion rate: {report['eventual_completion_rate']:.4f}",
        "",
        "## Gate Checks",
        "",
        "| Check | Value | Target |",
        "| --- | ---: | ---: |",
        f"| MTU violations | {report['mtu_violations']} | 0 |",
        f"| Initial datagram min-size violations | {report['initial_datagram_min_size_violations']} | 0 |",
        f"| Initial datagram MTU violations | {report['initial_datagram_mtu_violations']} | 0 |",
        f"| Amplification violations | {report['amp_violations']} | 0 |",
        f"| CWND violations | {report['cwnd_violations']} | 0 |",
        f"| Duplicate cap violations | {report['duplicate_cap_violations']} | 0 |",
        f"| CFB boundary violations | {report['cfb_boundary_violations']} | 0 |",
        f"| CFB reliability violations | {report['cfb_reliability_violations']} | 0 |",
        f"| CFB infeasible marking violations | {report['cfb_infeasible_marking_violations']} | 0 |",
        f"| Baseline hash collisions | {report['baseline_hash_collisions']} | 0 |",
        f"| Duplicate primary keys | {report['duplicate_primary_keys']} | 0 |",
        f"| Missing CSV fields | {len(report['missing_csv_fields'])} | 0 |",
        f"| Missing required values | {report['missing_required_values']} | 0 |",
        f"| Same-seed reproducibility failures | {report['same_seed_reproducibility_failures']} | 0 |",
        f"| Different-seed diversity failures | {report['different_seed_diversity_failures']} | 0 |",
        f"| Global RNG contamination | {report['global_rng_contamination']} | 0 |",
        f"| deadline_met but completion > deadline | {report['deadline_met_completion_time_violations']} | 0 |",
        f"| deadline_met but not eventual | {report['deadline_met_eventual_completion_violations']} | 0 |",
        "",
        "## Mechanism Summary",
        "",
    ]
    for mech, data in report["by_mechanism"].items():
        lat = data["deadline_success_latency"]
        lines.extend([
            f"### {mech}: {data['label']}",
            f"- DCR: {data['dcr']:.4f}",
            f"- Eventual completion: {data['eventual_completion_rate']:.4f}",
            f"- Deadline-success median/p95/p99 latency: {lat['median']}/{lat['p95']}/{lat['p99']}",
            f"- Mean requested/actual padding wire bytes: {data['requested_padding_wire_mean']:.2f}/{data['actual_padding_wire_mean']:.2f}",
            f"- Mean duplicate wire bytes: {data['duplicate_wire_mean']:.2f}",
            f"- Mean PTO count: {data['pto_mean']:.4f}",
            "",
        ])
    with open(REPORT_MD_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main():
    os.makedirs(RESULTS_DIR, exist_ok=True)
    os.makedirs(VALIDATION_DIR, exist_ok=True)
    if not os.path.exists(DATASET_PATH):
        print(f"[ERROR] Dataset not found: {DATASET_PATH}. Run python -m experiments.generate_paths first.")
        sys.exit(1)

    df = pd.read_csv(DATASET_PATH).head(20)
    print(f"[INFO] Loaded {len(df)} pilot paths", flush=True)
    print("[INFO] Precomputing pilot CFB cache", flush=True)
    cfb_cache = precompute_cfb(df, CFB_CACHE_PATH, K_screen=100, K_final=500)
    hash_rows = write_baseline_hashes(HASH_PATH)

    args = []
    for _, row in df.iterrows():
        path_dict = row.to_dict()
        for profile_id in PROFILES:
            cfb_record = cfb_cache[(path_dict["path_id"], profile_id)]
            for mechanism in MECHANISMS:
                for seed in range(N_SEEDS):
                    args.append((path_dict, profile_id, mechanism, seed, cfb_record, 300000, DEADLINE_MS))

    print(f"[INFO] Running {len(args)} pilot simulations", flush=True)
    t0 = time.time()
    workers = max(1, multiprocessing.cpu_count() - 1)
    with multiprocessing.Pool(processes=workers) as pool:
        rows = list(pool.imap_unordered(_run_args, args, chunksize=64))
    elapsed = time.time() - t0

    with open(PILOT_CSV_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=REQUIRED_RESULT_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"[INFO] Saved pilot results to {PILOT_CSV_PATH}", flush=True)

    res_df = pd.DataFrame(rows)
    report = validate_pilot(res_df, hash_rows, elapsed)
    write_report(report)
    print(f"[INFO] Pilot validation status: {report['status']}", flush=True)
    if report["status"] != "PASSED":
        sys.exit(1)


if __name__ == "__main__":
    main()
