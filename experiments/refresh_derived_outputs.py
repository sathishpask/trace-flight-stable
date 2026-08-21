# -*- coding: utf-8 -*-
"""Refresh derived outputs after CFB and mechanism-list corrections."""

import json
import math
import os
import sys

import pandas as pd

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from experiments.common import DEADLINE_MS, precompute_cfb, write_baseline_hashes

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(BASE_DIR)
DATASET_PATH = os.path.join(BASE_DIR, "dataset", "synthetic_paths.csv")
RESULTS_DIR = os.path.join(BASE_DIR, "results")
VALIDATION_DIR = os.path.join(ROOT_DIR, "validation")
FULL_RESULTS = os.path.join(RESULTS_DIR, "pq_flighttrace.csv")
PILOT_RESULTS = os.path.join(RESULTS_DIR, "pilot_results.csv")
CFB_FULL = os.path.join(RESULTS_DIR, "cfb_cache_full.csv")
CFB_PILOT = os.path.join(RESULTS_DIR, "cfb_cache_pilot.csv")
HASH_PATH = os.path.join(RESULTS_DIR, "baseline_config_hashes.csv")
BEHAVIOUR_REPORT = os.path.join(VALIDATION_DIR, "effective_behavior_report.json")


def _bool_series(series):
    return series.astype(str).str.lower().isin(["true", "1", "yes"])


def _merge_cfb(results_path, cache_path):
    df = pd.read_csv(results_path)
    original_rows = len(df)
    b6_rows = int((df["mechanism"] == "B6").sum()) if "mechanism" in df else 0
    df = df[df["mechanism"] != "B6"].copy()
    cache = pd.read_csv(cache_path)
    cache = cache.rename(columns={
        "predicted_probability": "cfb_predicted_probability",
        "wilson_lower_bound": "cfb_wilson_lower_bound",
        "screening_trials": "cfb_screening_trials",
        "confirmation_trials": "cfb_confirmation_trials",
        "mechanism": "cfb_mechanism",
    })
    drop_cols = [
        "cfb_feasible", "cfb_bytes", "cfb_predicted_probability",
        "cfb_wilson_lower_bound", "cfb_screening_trials",
        "cfb_confirmation_trials", "cfb_trials",
    ]
    df = df.drop(columns=[c for c in drop_cols if c in df.columns])
    df = df.merge(
        cache[[
            "path_id", "profile_id", "cfb_feasible", "cfb_bytes",
            "cfb_predicted_probability", "cfb_wilson_lower_bound",
            "cfb_screening_trials", "cfb_confirmation_trials",
        ]],
        on=["path_id", "profile_id"],
        how="left",
    )
    df.to_csv(results_path, index=False)
    return {"path": results_path, "original_rows": original_rows, "removed_b6_rows": b6_rows, "updated_rows": len(df)}


def _b1_b6_equivalence_report(full_results_path):
    if not os.path.exists(full_results_path):
        return {}
    df = pd.read_csv(full_results_path)
    if "B6" not in set(df.get("mechanism", [])):
        return {"available": False, "reason": "B6 rows already absent"}
    key = ["path_id", "profile_id", "simulation_seed"]
    b1 = df[df["mechanism"] == "B1"].set_index(key)
    b6 = df[df["mechanism"] == "B6"].set_index(key)
    joined = b1.add_prefix("b1_").join(b6.add_prefix("b6_"), how="inner")
    fields = {
        "deadline_outcomes": ("deadline_met", lambda s: _bool_series(s)),
        "completion_times": ("completion_time_ms", lambda s: pd.to_numeric(s, errors="coerce").round(9)),
        "pto_counts": ("pto_count", lambda s: pd.to_numeric(s, errors="coerce")),
        "retransmitted_bytes": ("retransmitted_wire_bytes", lambda s: pd.to_numeric(s, errors="coerce").fillna(0.0)),
    }
    identical_masks = []
    field_report = {}
    for label, (column, normalizer) in fields.items():
        left = normalizer(joined[f"b1_{column}"])
        right = normalizer(joined[f"b6_{column}"])
        mask = left.eq(right)
        identical_masks.append(mask)
        field_report[label] = {
            "identical_rows": int(mask.sum()),
            "paired_rows": int(len(mask)),
            "all_identical": bool(mask.all()),
        }
    all_mask = identical_masks[0]
    for mask in identical_masks[1:]:
        all_mask = all_mask & mask
    report = {
        "available": True,
        "mechanism_pair": "B1_vs_B6",
        "paired_rows": int(len(joined)),
        "equivalent_rows": int(all_mask.sum()),
        "fields": field_report,
        "selected_recovery_segments": {
            "available": False,
            "all_identical": None,
            "reason": "Historical full CSV did not store selected recovery segment fingerprints; B6 is removed rather than retained as a behavioural baseline.",
        },
    }
    os.makedirs(os.path.dirname(BEHAVIOUR_REPORT), exist_ok=True)
    with open(BEHAVIOUR_REPORT, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    return report


def main():
    os.makedirs(RESULTS_DIR, exist_ok=True)
    os.makedirs(VALIDATION_DIR, exist_ok=True)
    if not os.path.exists(DATASET_PATH):
        raise FileNotFoundError(DATASET_PATH)
    paths = pd.read_csv(DATASET_PATH)

    behaviour = _b1_b6_equivalence_report(FULL_RESULTS)
    print(f"[INFO] B1/B6 equivalent rows: {behaviour.get('equivalent_rows', 'unavailable')}")

    print("[INFO] Regenerating pilot CFB cache with 100/500 trials")
    precompute_cfb(paths.head(20), CFB_PILOT, K_screen=100, K_final=500)
    print("[INFO] Regenerating full CFB cache with 100/500 trials")
    precompute_cfb(paths.head(500), CFB_FULL, K_screen=100, K_final=500)

    write_baseline_hashes(HASH_PATH)
    updates = []
    if os.path.exists(PILOT_RESULTS):
        updates.append(_merge_cfb(PILOT_RESULTS, CFB_PILOT))
    if os.path.exists(FULL_RESULTS):
        updates.append(_merge_cfb(FULL_RESULTS, CFB_FULL))
    for update in updates:
        print(
            f"[INFO] Updated {update['path']}: {update['original_rows']} -> "
            f"{update['updated_rows']} rows; removed B6 rows={update['removed_b6_rows']}"
        )


if __name__ == "__main__":
    main()
