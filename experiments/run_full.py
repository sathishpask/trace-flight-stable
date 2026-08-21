# -*- coding: utf-8 -*-
"""Run the full TRACE-FLIGHT sweep and save plotting helper datasets."""

import csv
import json
import multiprocessing
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from experiments.common import (
    DEADLINE_MS,
    MECHANISMS,
    REQUIRED_RESULT_FIELDS,
    precompute_cfb,
    run_one_simulation,
    write_baseline_hashes,
)
from traceflight.algorithms import get_adaptive_padding, get_required_client_wire_bytes
from traceflight.metrics import evaluate_metrics
from traceflight.models import PROFILES
from traceflight.transport import Simulator

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATASET_PATH = os.path.join(BASE_DIR, "dataset", "synthetic_paths.csv")
RESULTS_DIR = os.path.join(BASE_DIR, "results")
RESULTS_CSV_PATH = os.path.join(RESULTS_DIR, "pq_flighttrace.csv")
CFB_CACHE_PATH = os.path.join(RESULTS_DIR, "cfb_cache_full.csv")
HASH_PATH = os.path.join(RESULTS_DIR, "baseline_config_hashes.csv")
FIG2_JSON_PATH = os.path.join(RESULTS_DIR, "fig2_timeline.json")
FIG7_CSV_PATH = os.path.join(RESULTS_DIR, "fig7_validation.csv")
FIG7_CONV_CSV_PATH = os.path.join(RESULTS_DIR, "fig7_convergence.csv")

N_SEEDS = 10


def _run_args(args):
    return run_one_simulation(*args)


def _deadline_success(result, deadline=DEADLINE_MS):
    return evaluate_metrics(result, deadline_ms=deadline)["deadline_met"]


def generate_fig2_and_fig7_data():
    print("[INFO] Generating saved helper data for figures", flush=True)
    path_row_fig2 = {
        "path_id": "figure_path",
        "rtt_median_ms": 100.0,
        "rtt_p95_ms": 115.0,
        "jitter_ms": 5.0,
        "loss_rate": 0.01,
        "loss_model": "independent",
        "mtu_est_bytes": 1200,
        "burst_loss_gb": 0.0,
        "bandwidth_mbps": 10.0,
        "queue_capacity_bytes": 50000,
    }

    sim_p0 = Simulator(path_row_fig2, profile_id="P0", seed=42)
    sim_p0.active_scheduler = "DEFAULT"
    r_p0 = sim_p0.run_simulation()

    sim_p2_def = Simulator(path_row_fig2, profile_id="P2", seed=42)
    sim_p2_def.active_scheduler = "DEFAULT"
    r_p2_def = sim_p2_def.run_simulation()

    pad = get_adaptive_padding(PROFILES["P2"].total_bytes, 1200)
    sim_p2_tf = Simulator(path_row_fig2, profile_id="P2", seed=42)
    sim_p2_tf.active_scheduler = "TRACE-FLIGHT"
    sim_p2_tf.adaptive_padding_bytes = pad
    sim_p2_tf.initial_flight_target_wire_bytes = get_required_client_wire_bytes(PROFILES["P2"].total_bytes, 1200)
    sim_p2_tf.selective_redundancy_active = True
    r_p2_tf = sim_p2_tf.run_simulation()

    fig2_data = {
        "p0": {
            "duration": sim_p0.completion_time,
            "deadline_met": _deadline_success(r_p0),
            "timeline": sim_p0.handshake_timeline,
        },
        "p2_def": {
            "duration": sim_p2_def.completion_time,
            "deadline_met": _deadline_success(r_p2_def),
            "timeline": sim_p2_def.handshake_timeline,
        },
        "p2_tf": {
            "duration": sim_p2_tf.completion_time,
            "deadline_met": _deadline_success(r_p2_tf),
            "timeline": sim_p2_tf.handshake_timeline,
        },
    }
    with open(FIG2_JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(fig2_data, f, indent=2)

    ctrl_path = {
        "path_id": "loss_sweep",
        "rtt_median_ms": 40.0,
        "rtt_p95_ms": 44.0,
        "jitter_ms": 0.0,
        "loss_rate": 0.0,
        "loss_model": "independent",
        "mtu_est_bytes": 1200,
        "burst_loss_gb": 0.0,
        "bandwidth_mbps": 100.0,
        "queue_capacity_bytes": 102400,
    }
    loss_rates_sweep = [0.00, 0.01, 0.02, 0.03, 0.05, 0.07, 0.10]
    k_valid = 200
    fig7_records = []
    for lr in loss_rates_sweep:
        path = dict(ctrl_path, loss_rate=lr)
        misses = 0
        for seed in range(k_valid):
            sim = Simulator(path, profile_id="P2", deadline=DEADLINE_MS, seed=seed)
            sim.active_scheduler = "DEFAULT"
            result = sim.run_simulation()
            if not _deadline_success(result):
                misses += 1
        observed_deadline_miss = misses / k_valid * 100
        first_flight_loss_upper_bound = (1.0 - (1.0 - lr) ** 10) * 100
        fig7_records.append({
            "loss_rate": lr,
            "observed_deadline_miss_after_recovery": observed_deadline_miss,
            "first_flight_packet_loss_upper_bound": first_flight_loss_upper_bound,
        })
    pd.DataFrame(fig7_records).to_csv(FIG7_CSV_PATH, index=False)

    path3 = dict(ctrl_path, loss_rate=0.03)
    dcr_samples = []
    for seed in range(500):
        sim = Simulator(path3, profile_id="P2", deadline=DEADLINE_MS, seed=seed)
        result = sim.run_simulation()
        dcr_samples.append(1 if _deadline_success(result) else 0)
    sample_sizes = [20, 50, 100, 200, 500]
    rng = np.random.default_rng(0)
    rows = []
    for size in sample_sizes:
        boot_means = [rng.choice(dcr_samples, size=size, replace=True).mean() for _ in range(2000)]
        rows.append({
            "sample_size": size,
            "ci_width": (np.percentile(boot_means, 97.5) - np.percentile(boot_means, 2.5)) * 100,
        })
    pd.DataFrame(rows).to_csv(FIG7_CONV_CSV_PATH, index=False)


def main():
    os.makedirs(RESULTS_DIR, exist_ok=True)
    if not os.path.exists(DATASET_PATH):
        print(f"[ERROR] Dataset not found: {DATASET_PATH}. Run python -m experiments.generate_paths first.")
        sys.exit(1)

    df = pd.read_csv(DATASET_PATH).head(500)
    print(f"[INFO] Loaded {len(df)} paths for full sweep", flush=True)
    write_baseline_hashes(HASH_PATH)

    print("[INFO] Precomputing full CFB cache", flush=True)
    cfb_cache = precompute_cfb(df, CFB_CACHE_PATH, K_screen=100, K_final=500)

    args = []
    for _, row in df.iterrows():
        path_dict = row.to_dict()
        for profile_id in PROFILES:
            cfb_record = cfb_cache[(path_dict["path_id"], profile_id)]
            for mechanism in MECHANISMS:
                for seed in range(N_SEEDS):
                    args.append((path_dict, profile_id, mechanism, seed, cfb_record, 400000, DEADLINE_MS))

    for stale in [RESULTS_CSV_PATH, FIG2_JSON_PATH, FIG7_CSV_PATH, FIG7_CONV_CSV_PATH]:
        if os.path.exists(stale):
            os.remove(stale)

    print(f"[INFO] Running {len(args)} full simulations", flush=True)
    t0 = time.time()
    workers = max(1, multiprocessing.cpu_count() - 1)
    with open(RESULTS_CSV_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=REQUIRED_RESULT_FIELDS)
        writer.writeheader()
        with multiprocessing.Pool(processes=workers) as pool:
            for idx, row in enumerate(pool.imap_unordered(_run_args, args, chunksize=128), start=1):
                writer.writerow(row)
                if idx % 10000 == 0:
                    elapsed = time.time() - t0
                    rate = idx / max(elapsed, 1e-9)
                    eta = (len(args) - idx) / max(rate, 1e-9)
                    print(f"[INFO] {idx}/{len(args)} complete, ETA {eta:.1f}s", flush=True)

    print(f"[SUCCESS] Full sweep saved to {RESULTS_CSV_PATH}", flush=True)
    print(f"[INFO] Full sweep elapsed seconds: {time.time() - t0:.2f}", flush=True)
    generate_fig2_and_fig7_data()


if __name__ == "__main__":
    main()
