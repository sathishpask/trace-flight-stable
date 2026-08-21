# -*- coding: utf-8 -*-
"""Refresh only full-sweep rows affected by Initial-flight packetization."""

import csv
import multiprocessing
import os
import sys
import time

import pandas as pd

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from experiments.common import (
    DEADLINE_MS,
    REQUIRED_RESULT_FIELDS,
    precompute_cfb,
    run_one_simulation,
    write_baseline_hashes,
)
from experiments.run_full import generate_fig2_and_fig7_data
from traceflight.models import PROFILES

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATASET_PATH = os.path.join(BASE_DIR, "dataset", "synthetic_paths.csv")
RESULTS_DIR = os.path.join(BASE_DIR, "results")
FULL_RESULTS = os.path.join(RESULTS_DIR, "pq_flighttrace.csv")
CFB_FULL = os.path.join(RESULTS_DIR, "cfb_cache_full.csv")
HASH_PATH = os.path.join(RESULTS_DIR, "baseline_config_hashes.csv")

AFFECTED_MECHANISMS = ["B2", "B3", "A1", "A3"]
UNAFFECTED_MECHANISMS = ["B1", "A2", "B4", "B5"]
PRIMARY_KEY = ["path_id", "profile_id", "mechanism", "simulation_seed"]
N_SEEDS = 10
SEED_BASE = 400000


def _run_args(args):
    return run_one_simulation(*args)


def _bool_series(series):
    return series.astype(str).str.lower().isin(["true", "1", "yes"])


def _merge_cfb_columns(df, cache_path):
    cache = pd.read_csv(cache_path)
    cache = cache.rename(columns={
        "predicted_probability": "cfb_predicted_probability",
        "wilson_lower_bound": "cfb_wilson_lower_bound",
        "screening_trials": "cfb_screening_trials",
        "confirmation_trials": "cfb_confirmation_trials",
    })
    cfb_cols = [
        "cfb_feasible",
        "cfb_bytes",
        "cfb_predicted_probability",
        "cfb_wilson_lower_bound",
        "cfb_screening_trials",
        "cfb_confirmation_trials",
    ]
    df = df.drop(columns=[col for col in cfb_cols if col in df.columns])
    return df.merge(cache[["path_id", "profile_id", *cfb_cols]], on=["path_id", "profile_id"], how="left")


def _fill_unaffected_initial_fields(df):
    df = df.copy()
    defaults = {
        "required_client_wire_bytes": 1200.0,
        "actual_client_initial_wire_bytes": 1200.0,
        "requested_padding_wire_bytes": 0.0,
        "actual_padding_wire_bytes": 0.0,
        "initial_datagram_min_size_violations": 0,
        "initial_datagram_mtu_violations": 0,
    }
    for col, value in defaults.items():
        if col not in df.columns:
            df[col] = value
        else:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(value)
    if "padding_wire_bytes" in df.columns:
        df["padding_wire_bytes"] = pd.to_numeric(df["padding_wire_bytes"], errors="coerce").fillna(0.0)
    if "padding_payload_bytes" in df.columns:
        df["padding_payload_bytes"] = pd.to_numeric(df["padding_payload_bytes"], errors="coerce").fillna(0.0)
    return df


def main():
    os.makedirs(RESULTS_DIR, exist_ok=True)
    if not os.path.exists(DATASET_PATH):
        raise FileNotFoundError(DATASET_PATH)
    if not os.path.exists(FULL_RESULTS):
        raise FileNotFoundError(FULL_RESULTS)

    paths = pd.read_csv(DATASET_PATH).head(500)
    existing = pd.read_csv(FULL_RESULTS)
    unaffected = existing[existing["mechanism"].isin(UNAFFECTED_MECHANISMS)].copy()
    unaffected = _fill_unaffected_initial_fields(unaffected)

    print("[INFO] Regenerating full CFB cache with 100/500 trials", flush=True)
    cfb_cache = precompute_cfb(paths, CFB_FULL, K_screen=100, K_final=500)
    write_baseline_hashes(HASH_PATH)

    args = []
    for _, row in paths.iterrows():
        path_dict = row.to_dict()
        for profile_id in PROFILES:
            cfb_record = cfb_cache[(path_dict["path_id"], profile_id)]
            for mechanism in AFFECTED_MECHANISMS:
                for seed in range(N_SEEDS):
                    args.append((path_dict, profile_id, mechanism, seed, cfb_record, SEED_BASE, DEADLINE_MS))

    print(f"[INFO] Running {len(args)} affected full simulations", flush=True)
    t0 = time.time()
    workers = max(1, multiprocessing.cpu_count() - 1)
    with multiprocessing.Pool(processes=workers) as pool:
        affected_rows = list(pool.imap_unordered(_run_args, args, chunksize=128))
    print(f"[INFO] Affected rerun elapsed seconds: {time.time() - t0:.2f}", flush=True)

    affected = pd.DataFrame(affected_rows)
    merged = pd.concat([unaffected, affected], ignore_index=True, sort=False)
    merged = _merge_cfb_columns(merged, CFB_FULL)
    merged["cfb_feasible"] = _bool_series(merged["cfb_feasible"])
    merged = merged[REQUIRED_RESULT_FIELDS]
    merged = merged.sort_values(PRIMARY_KEY).reset_index(drop=True)

    duplicate_keys = int(merged.duplicated(PRIMARY_KEY).sum())
    if len(affected) != 80000:
        raise RuntimeError(f"Expected 80000 affected rows, found {len(affected)}")
    if len(unaffected) != 80000:
        raise RuntimeError(f"Expected 80000 retained unaffected rows, found {len(unaffected)}")
    if len(merged) != 160000:
        raise RuntimeError(f"Expected 160000 merged rows, found {len(merged)}")
    if duplicate_keys:
        raise RuntimeError(f"Duplicate primary keys after merge: {duplicate_keys}")

    with open(FULL_RESULTS, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=REQUIRED_RESULT_FIELDS)
        writer.writeheader()
        writer.writerows(merged.to_dict("records"))

    generate_fig2_and_fig7_data()
    print(f"[SUCCESS] Merged full results saved to {FULL_RESULTS}", flush=True)
    print("[INFO] Reran affected mechanisms only: B2, B3, A1, A3", flush=True)


if __name__ == "__main__":
    main()
