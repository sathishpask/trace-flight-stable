# -*- coding: utf-8 -*-
"""Shared experiment definitions and result formatting."""

import csv
import hashlib
import json
import math
import os
import multiprocessing

from traceflight.algorithms import (
    estimate_cfb_record,
    get_adaptive_padding,
    get_required_client_wire_bytes,
)
from traceflight.metrics import evaluate_metrics
from traceflight.models import PROFILES
from traceflight.transport import Simulator

DEADLINE_MS = 300.0
RELIABILITY = 0.90

MECHANISMS = {
    "B1": "Default QUIC",
    "B2": "Fixed 2,400-byte Initial flight",
    "B3": "Fixed 3,600-byte Initial flight",
    "B4": "Retry",
    "B5": "Duplicate-all",
    "A1": "Adaptive padding",
    "A2": "Completion-aware recovery scheduler",
    "A3": "Full TRACE-FLIGHT",
}

REQUIRED_RESULT_FIELDS = [
    "path_id",
    "profile_id",
    "mechanism",
    "simulation_seed",
    "deadline_ms",
    "eventually_completed",
    "deadline_met",
    "completion_time_ms",
    "censor_time_ms",
    "rtt_median_ms",
    "rtt_p95_ms",
    "jitter_ms",
    "loss_rate",
    "loss_model",
    "burst_loss_gb",
    "bandwidth_mbps",
    "queue_capacity_bytes",
    "mtu_est_bytes",
    "handshake_datagram_bytes",
    "required_client_wire_bytes",
    "actual_client_initial_wire_bytes",
    "requested_padding_wire_bytes",
    "actual_padding_wire_bytes",
    "padding_payload_bytes",
    "padding_wire_bytes",
    "duplicate_payload_bytes",
    "duplicate_wire_bytes",
    "retransmitted_payload_bytes",
    "retransmitted_wire_bytes",
    "pto_count",
    "queue_drops",
    "amplification_blocked_time_ms",
    "amp_violations",
    "cwnd_violations",
    "max_amp_ratio",
    "original_server_datagrams",
    "retransmission_datagrams",
    "duplicate_datagrams",
    "client_initial_datagrams",
    "initial_datagram_min_size_violations",
    "initial_datagram_mtu_violations",
    "ack_datagrams",
    "total_transmitted_wire_bytes",
    "cfb_feasible",
    "cfb_bytes",
    "cfb_predicted_probability",
    "cfb_wilson_lower_bound",
    "cfb_screening_trials",
    "cfb_confirmation_trials",
]


def get_config(mechanism, profile_total, mtu):
    """Return a canonical mechanism configuration."""
    if mechanism == "B1":
        return {
            "scheduler": "DEFAULT",
            "padding_policy": "none",
            "padding_payload_bytes": 0,
            "retry_mode": False,
            "selective_redundancy": False,
            "duplicate_mode": "SELECTIVE",
            "redundancy_cap": 0.25,
        }
    if mechanism == "B2":
        return {
            "scheduler": "DEFAULT",
            "padding_policy": "fixed-initial-flight-target",
            "initial_flight_target_wire_bytes": 2400,
            "padding_payload_bytes": 1200,
            "retry_mode": False,
            "selective_redundancy": False,
            "duplicate_mode": "SELECTIVE",
            "redundancy_cap": 0.25,
        }
    if mechanism == "B3":
        return {
            "scheduler": "DEFAULT",
            "padding_policy": "fixed-initial-flight-target",
            "initial_flight_target_wire_bytes": 3600,
            "padding_payload_bytes": 2400,
            "retry_mode": False,
            "selective_redundancy": False,
            "duplicate_mode": "SELECTIVE",
            "redundancy_cap": 0.25,
        }
    if mechanism == "B4":
        return {
            "scheduler": "DEFAULT",
            "padding_policy": "none",
            "padding_payload_bytes": 0,
            "retry_mode": True,
            "selective_redundancy": False,
            "duplicate_mode": "SELECTIVE",
            "redundancy_cap": 0.25,
        }
    if mechanism == "B5":
        return {
            "scheduler": "DEFAULT",
            "padding_policy": "none",
            "padding_payload_bytes": 0,
            "retry_mode": False,
            "selective_redundancy": False,
            "duplicate_mode": "ALL",
            "redundancy_cap": 1.00,
        }
    if mechanism == "A1":
        required_wire = get_required_client_wire_bytes(profile_total, mtu)
        return {
            "scheduler": "DEFAULT",
            "padding_policy": "adaptive-three-times-budget",
            "padding_payload_bytes": get_adaptive_padding(profile_total, mtu),
            "required_client_wire_bytes": required_wire,
            "retry_mode": False,
            "selective_redundancy": False,
            "duplicate_mode": "SELECTIVE",
            "redundancy_cap": 0.25,
        }
    if mechanism == "A2":
        return {
            "scheduler": "TRACE-FLIGHT",
            "padding_policy": "none",
            "padding_payload_bytes": 0,
            "retry_mode": False,
            "selective_redundancy": False,
            "duplicate_mode": "SELECTIVE",
            "redundancy_cap": 0.25,
        }
    if mechanism == "A3":
        required_wire = get_required_client_wire_bytes(profile_total, mtu)
        return {
            "scheduler": "TRACE-FLIGHT",
            "padding_policy": "adaptive-three-times-budget",
            "padding_payload_bytes": get_adaptive_padding(profile_total, mtu),
            "required_client_wire_bytes": required_wire,
            "retry_mode": False,
            "selective_redundancy": True,
            "duplicate_mode": "SELECTIVE",
            "redundancy_cap": 0.25,
        }
    raise ValueError(f"Unknown mechanism: {mechanism}")


def canonicalize_config_for_hash(config):
    canonical = dict(config)
    if canonical.get("padding_policy", "none").startswith("adaptive-"):
        canonical.pop("padding_payload_bytes", None)
        canonical.pop("required_client_wire_bytes", None)
    return canonical


def canonical_config_hash(config):
    canonical = json.dumps(canonicalize_config_for_hash(config), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def write_baseline_hashes(path, mtu=1200):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    rows = []
    profile = PROFILES["P2"]
    for mechanism in sorted(MECHANISMS):
        cfg = get_config(mechanism, profile.total_bytes, mtu)
        rows.append({
            "mechanism": mechanism,
            "label": MECHANISMS[mechanism],
            "canonical_config": json.dumps(canonicalize_config_for_hash(cfg), sort_keys=True),
            "config_hash": canonical_config_hash(cfg),
        })
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    return rows


def has_baseline_hash_collision(rows):
    hashes = [row["config_hash"] for row in rows]
    return len(hashes) != len(set(hashes))


def _cfb_task(args):
    path_dict, profile_id, deadline_ms, reliability, k_screen, k_final = args
    profile = PROFILES[profile_id]
    rec = estimate_cfb_record(
        path_dict,
        profile,
        reliability=reliability,
        deadline_ms=deadline_ms,
        K_screen=k_screen,
        K_final=k_final,
        seed_base_screen=100000,
        seed_base_confirm=200000,
        cfb_mechanism="adaptive-three-times-budget",
    )
    return {
        "path_id": path_dict["path_id"],
        "profile_id": profile_id,
        **rec,
    }


def precompute_cfb(df, output_path, deadline_ms=DEADLINE_MS, reliability=RELIABILITY,
                   K_screen=100, K_final=500, workers=None):
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    tasks = []
    for _, row in df.iterrows():
        path_dict = row.to_dict()
        for profile_id in PROFILES:
            tasks.append((path_dict, profile_id, deadline_ms, reliability, K_screen, K_final))
    if workers == 1:
        rows = [_cfb_task(task) for task in tasks]
    else:
        n_workers = workers or max(1, multiprocessing.cpu_count() - 1)
        with multiprocessing.Pool(processes=n_workers) as pool:
            rows = list(pool.imap_unordered(_cfb_task, tasks, chunksize=4))
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        fieldnames = [
            "path_id", "profile_id", "cfb_feasible", "cfb_bytes",
            "predicted_probability", "wilson_lower_bound",
            "screening_trials", "confirmation_trials",
            "deadline_ms", "reliability", "mechanism",
        ]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return {(r["path_id"], r["profile_id"]): r for r in rows}


def run_one_simulation(path_row, profile_id, mechanism, seed_index, cfb_record,
                       seed_base, deadline_ms=DEADLINE_MS, config=None,
                       sim_options=None):
    """Run one row.  ``config`` overrides ``get_config`` (used by the
    non-oracle padding study); ``mechanism`` is then only a label.
    ``sim_options`` sets Simulator attributes such as ``require_client_hello``."""
    profile = PROFILES[profile_id]
    actual_seed = seed_base + seed_index
    sim = Simulator(path_row, profile_id=profile_id, deadline=deadline_ms, seed=actual_seed)
    for key, value in (sim_options or {}).items():
        if not hasattr(sim, key):
            raise AttributeError(f"Unknown simulator option: {key}")
        setattr(sim, key, value)
    cfg = config if config is not None else get_config(mechanism, profile.total_bytes, sim.mtu)
    sim.active_scheduler = cfg["scheduler"]
    sim.adaptive_padding_bytes = cfg["padding_payload_bytes"]
    sim.initial_flight_target_wire_bytes = cfg.get(
        "initial_flight_target_wire_bytes",
        cfg.get("required_client_wire_bytes"),
    )
    sim.retry_mode = cfg["retry_mode"]
    sim.selective_redundancy_active = cfg["selective_redundancy"]
    sim.duplicate_mode = cfg["duplicate_mode"]
    sim.redundancy_cap = cfg["redundancy_cap"]

    result = sim.run_simulation()
    metrics = evaluate_metrics(result, deadline_ms=deadline_ms)

    cfb_record = cfb_record or {}
    completion_time = metrics["completion_time_ms"]
    return {
        "path_id": path_row["path_id"],
        "profile_id": profile_id,
        "mechanism": mechanism,
        "simulation_seed": actual_seed,
        "deadline_ms": deadline_ms,
        "eventually_completed": metrics["eventually_completed"],
        "deadline_met": metrics["deadline_met"],
        "completion_time_ms": completion_time if completion_time is not None else math.nan,
        "censor_time_ms": metrics["censor_time_ms"],
        "rtt_median_ms": path_row["rtt_median_ms"],
        "rtt_p95_ms": path_row["rtt_p95_ms"],
        "jitter_ms": path_row["jitter_ms"],
        "loss_rate": path_row["loss_rate"],
        "loss_model": path_row.get("loss_model", "independent"),
        "burst_loss_gb": path_row.get("burst_loss_gb", 0.0),
        "bandwidth_mbps": path_row.get("bandwidth_mbps", 10.0),
        "queue_capacity_bytes": path_row.get("queue_capacity_bytes", 50000),
        "mtu_est_bytes": sim.path_mtu,
        "handshake_datagram_bytes": sim.mtu,
        "required_client_wire_bytes": result["required_client_wire_bytes"],
        "actual_client_initial_wire_bytes": result["actual_client_initial_wire_bytes"],
        "requested_padding_wire_bytes": result["requested_padding_wire_bytes"],
        "actual_padding_wire_bytes": result["actual_padding_wire_bytes"],
        "padding_payload_bytes": result["padding_payload_bytes"],
        "padding_wire_bytes": result["padding_wire_bytes"],
        "duplicate_payload_bytes": result["duplicate_payload_bytes"],
        "duplicate_wire_bytes": result["duplicate_wire_bytes"],
        "retransmitted_payload_bytes": result["retransmitted_payload_bytes"],
        "retransmitted_wire_bytes": result["retransmitted_wire_bytes"],
        "pto_count": result["pto_count"],
        "queue_drops": result["queue_drops"],
        "amplification_blocked_time_ms": result["amplification_blocked_time"],
        "amp_violations": result["amp_violations"],
        "cwnd_violations": result["cwnd_violations"],
        "max_amp_ratio": result["max_amp_ratio"],
        "original_server_datagrams": result["original_server_datagrams"],
        "retransmission_datagrams": result["retransmission_datagrams"],
        "duplicate_datagrams": result["duplicate_datagrams"],
        "client_initial_datagrams": result["client_initial_datagrams"],
        "initial_datagram_min_size_violations": result["initial_datagram_min_size_violations"],
        "initial_datagram_mtu_violations": result["initial_datagram_mtu_violations"],
        "ack_datagrams": result["ack_datagrams"],
        "total_transmitted_wire_bytes": result["total_transmitted_wire_bytes"],
        "cfb_feasible": cfb_record.get("cfb_feasible", True),
        "cfb_bytes": cfb_record.get("cfb_bytes", profile.total_bytes),
        "cfb_predicted_probability": cfb_record.get("predicted_probability", math.nan),
        "cfb_wilson_lower_bound": cfb_record.get("wilson_lower_bound", math.nan),
        "cfb_screening_trials": cfb_record.get("screening_trials", 0),
        "cfb_confirmation_trials": cfb_record.get("confirmation_trials", 0),
    }
