# -*- coding: utf-8 -*-
"""Prepare a provenance-safe Linux QUIC testbed execution package.

The source path file is synthetic.  This program selects representative
conditions from it but never relabels them as measured observations.  Empty
measurement templates are emitted separately for real testbed results.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import random
from collections import Counter

from traceflight.models import PROFILES


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(ROOT, "experiments", "dataset", "synthetic_paths.csv")
OUT_DIR = os.path.join(ROOT, "testbed", "dataset")
SCENARIOS = os.path.join(OUT_DIR, "testbed_scenarios.csv")
MANIFEST = os.path.join(OUT_DIR, "run_manifest.csv")
PROFILES_PATH = os.path.join(OUT_DIR, "crypto_profiles_initial.csv")
RESULT_TEMPLATE = os.path.join(OUT_DIR, "measured_connections.csv")
PROFILE_TEMPLATE = os.path.join(OUT_DIR, "measured_crypto_profiles.csv")
EVENT_TEMPLATE = os.path.join(OUT_DIR, "measured_events.csv")
PROVENANCE = os.path.join(OUT_DIR, "provenance.json")
REPORT = os.path.join(ROOT, "testbed", "dataset_validation_report.md")

SELECTION_SEED = 20260720
RUN_ORDER_SEED = 20260721
REPETITIONS = 100

MECHANISMS = [
    ("TB_B1", "default", "Default QUIC Initial policy"),
    ("TB_B2", "fixed_2400", "Fixed 2400-byte client Initial flight"),
    ("TB_B3", "fixed_3600", "Fixed 3600-byte client Initial flight"),
    ("TB_B4", "retry", "Stateless Retry/address validation"),
    ("TB_TK", "stored_token", "Previously issued address-validation token"),
    ("TB_AO", "oracle_adaptive", "Adaptive credit using measured exact server flight"),
    ("TB_AE", "estimated_adaptive", "Adaptive credit using prior-run cached estimate"),
]

RESULT_FIELDS = [
    "run_id", "run_order", "block_id", "scenario_id", "profile_id",
    "mechanism_id", "repetition", "testbed_seed", "source_type",
    "execution_status", "failure_reason", "client_host", "server_host",
    "router_host", "started_utc", "software_lock_sha256",
    "configured_rtt_ms", "configured_jitter_ms", "configured_loss_rate",
    "configured_loss_model", "configured_bandwidth_mbps", "configured_mtu_bytes",
    "observed_rtt_median_ms", "observed_rtt_p95_ms", "observed_loss_rate",
    "observed_throughput_mbps", "client_initial_wire_bytes",
    "server_crypto_initial_bytes", "server_crypto_handshake_bytes",
    "server_flight_wire_bytes", "server_flight_completion_ms",
    "tls_handshake_completion_ms", "quic_handshake_confirmed_ms",
    "http3_first_byte_ms", "address_validated_ms", "amplification_blocked_ms",
    "server_prevalidation_bytes_received", "server_prevalidation_bytes_sent",
    "max_amplification_ratio", "cwnd_violation_count", "mtu_violation_count",
    "retransmitted_wire_bytes", "pto_count", "packets_lost", "deadline_ms",
    "server_flight_deadline_met", "handshake_deadline_met", "qlog_path",
    "pcap_path", "keylog_path", "stdout_log_path", "stderr_log_path",
]

PROFILE_FIELDS = [
    "profile_id", "source_type", "quic_implementation", "quic_commit",
    "tls_backend", "tls_version", "pqc_provider", "pqc_provider_commit",
    "kem_group", "certificate_signature_algorithm", "certificate_chain_sha256",
    "certificate_chain_bytes", "client_hello_bytes", "server_hello_bytes",
    "encrypted_extensions_bytes", "certificate_message_bytes",
    "certificate_verify_bytes", "finished_bytes", "initial_crypto_bytes",
    "handshake_crypto_bytes", "total_server_crypto_bytes", "captured_run_id",
    "qlog_path", "pcap_path",
]

EVENT_FIELDS = [
    "run_id", "source_type", "time_ms", "endpoint", "event_category",
    "event_name", "packet_number_space", "packet_number", "datagram_wire_bytes",
    "crypto_offset", "crypto_length", "bytes_in_flight", "cwnd_bytes",
    "client_bytes_received_by_server", "server_bytes_sent_prevalidation",
    "address_validated", "qlog_path",
]


def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_source() -> list[dict]:
    with open(SOURCE, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        for key in ("rtt_median_ms", "rtt_p95_ms", "jitter_ms", "loss_rate",
                    "burst_loss_gb", "bandwidth_mbps"):
            row[key] = float(row[key])
        for key in ("mtu_est_bytes", "queue_capacity_bytes"):
            row[key] = int(float(row[key]))
    return rows


def quantile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    pos = (len(ordered) - 1) * q
    low, high = math.floor(pos), math.ceil(pos)
    if low == high:
        return ordered[low]
    return ordered[low] + (ordered[high] - ordered[low]) * (pos - low)


def bin_index(value: float, cuts: list[float]) -> int:
    return sum(value > cut for cut in cuts)


def select_scenarios(rows: list[dict]) -> list[dict]:
    """Select one medoid-like path from 4 RTT x 3 loss x 2 model strata."""
    rtt_cuts = [quantile([r["rtt_median_ms"] for r in rows], q) for q in (.25, .5, .75)]
    loss_cuts = [quantile([r["loss_rate"] for r in rows], q) for q in (1/3, 2/3)]
    groups = {}
    for row in rows:
        key = (bin_index(row["rtt_median_ms"], rtt_cuts),
               bin_index(row["loss_rate"], loss_cuts), row["loss_model"])
        groups.setdefault(key, []).append(row)

    selected = []
    for key in sorted(groups):
        candidates = groups[key]
        med_rtt = quantile([r["rtt_median_ms"] for r in candidates], .5)
        med_loss = quantile([r["loss_rate"] for r in candidates], .5)
        med_bw = quantile([r["bandwidth_mbps"] for r in candidates], .5)
        def distance(row):
            return (abs(row["rtt_median_ms"] - med_rtt) / max(med_rtt, 1)
                    + abs(row["loss_rate"] - med_loss) / max(med_loss, .001)
                    + .25 * abs(row["bandwidth_mbps"] - med_bw) / max(med_bw, 1))
        chosen = min(candidates, key=lambda row: (distance(row), row["path_id"]))
        selected.append((key, chosen))

    output = []
    for idx, (key, row) in enumerate(selected, 1):
        model = row["loss_model"]
        # The source has no GE transition matrix.  Correlation is therefore a
        # declared approximation, never represented as measured burst behavior.
        if model == "independent":
            loss_spec = f"loss random {100 * row['loss_rate']:.4f}% seed TESTBED_SEED"
            emulation_note = "exact configured random-loss rate"
        else:
            correlation = min(95.0, max(0.0, 100 * row["burst_loss_gb"]))
            loss_spec = (f"loss random {100 * row['loss_rate']:.4f}% "
                         f"{correlation:.1f}% seed TESTBED_SEED")
            emulation_note = "correlated-loss approximation; source lacks GE transition matrix"
        output.append({
            "scenario_id": f"S{idx:02d}",
            "source_type": "simulation_derived",
            "source_path_id": row["path_id"],
            "rtt_stratum": key[0], "loss_stratum": key[1],
            "configured_rtt_ms": row["rtt_median_ms"],
            "configured_one_way_delay_ms": round(row["rtt_median_ms"] / 2, 3),
            "configured_jitter_ms": row["jitter_ms"],
            "configured_loss_rate": row["loss_rate"],
            "configured_loss_model": model,
            "source_burst_parameter": row["burst_loss_gb"],
            "configured_bandwidth_mbps": row["bandwidth_mbps"],
            "configured_queue_bytes": row["queue_capacity_bytes"],
            "configured_mtu_bytes": row["mtu_est_bytes"],
            "netem_delay_spec": (f"delay {row['rtt_median_ms']/2:.3f}ms "
                                  f"{row['jitter_ms']/2:.3f}ms distribution normal"),
            "netem_loss_spec": loss_spec,
            "rate_spec": f"rate {row['bandwidth_mbps']:.3f}mbit",
            "emulation_note": emulation_note,
        })
    return output


def write_csv(path: str, fields: list[str], rows: list[dict]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def build_manifest(scenarios: list[dict]) -> list[dict]:
    rows = []
    for scenario in scenarios:
        for profile_id in PROFILES:
            for mechanism_id, policy, _ in MECHANISMS:
                for repetition in range(1, REPETITIONS + 1):
                    run_id = f"{scenario['scenario_id']}-{profile_id}-{mechanism_id}-R{repetition:03d}"
                    rows.append({
                        "run_id": run_id,
                        "scenario_id": scenario["scenario_id"],
                        "profile_id": profile_id,
                        "mechanism_id": mechanism_id,
                        "mechanism_policy": policy,
                        "repetition": repetition,
                        "testbed_seed": 900000 + len(rows),
                        "deadline_ms": 300,
                        "source_type": "execution_plan",
                    })
    random.Random(RUN_ORDER_SEED).shuffle(rows)
    for order, row in enumerate(rows, 1):
        row["run_order"] = order
        row["block_id"] = f"B{math.ceil(order / 1000):03d}"
    return rows


def main() -> None:
    source_rows = read_source()
    scenarios = select_scenarios(source_rows)
    manifest = build_manifest(scenarios)
    scenario_fields = list(scenarios[0])
    manifest_fields = ["run_id", "run_order", "block_id", "scenario_id",
                       "profile_id", "mechanism_id", "mechanism_policy",
                       "repetition", "testbed_seed", "deadline_ms", "source_type"]
    write_csv(SCENARIOS, scenario_fields, scenarios)
    write_csv(MANIFEST, manifest_fields, manifest)

    profile_rows = []
    for profile_id, profile in PROFILES.items():
        profile_rows.append({
            "profile_id": profile_id,
            "source_type": "simulation_assumption_not_measured",
            "profile_name": profile.name,
            "assumed_server_crypto_bytes": profile.total_bytes,
            "use_for_final_claims": "false",
            "replacement_required": "measured_crypto_profiles.csv",
        })
    write_csv(PROFILES_PATH, list(profile_rows[0]), profile_rows)
    write_csv(RESULT_TEMPLATE, RESULT_FIELDS, [])
    write_csv(PROFILE_TEMPLATE, PROFILE_FIELDS, [])
    write_csv(EVENT_TEMPLATE, EVENT_FIELDS, [])

    provenance = {
        "dataset_version": "1.0.0",
        "generated_utc_note": "deterministic package; execution timestamps belong in measured outputs",
        "source_file": os.path.relpath(SOURCE, ROOT),
        "source_sha256": sha256_file(SOURCE),
        "source_classification": "synthetic_pseudorandom_stress_envelope",
        "scenario_source_type": "simulation_derived",
        "measurement_source_type_required": "testbed_measured",
        "selection_method": "one medoid-like row per 4 RTT x 3 loss x 2 loss-model stratum",
        "selection_seed": SELECTION_SEED,
        "run_order_seed": RUN_ORDER_SEED,
        "scenario_count": len(scenarios),
        "profile_count": len(PROFILES),
        "mechanism_count": len(MECHANISMS),
        "repetitions_per_cell": REPETITIONS,
        "planned_run_count": len(manifest),
        "prohibited_claim": "selected scenarios are real Internet measurements",
    }
    with open(PROVENANCE, "w", encoding="utf-8") as handle:
        json.dump(provenance, handle, indent=2)

    counts = Counter(row["configured_loss_model"] for row in scenarios)
    unique_runs = len({row["run_id"] for row in manifest})
    status = (len(scenarios) == 24 and unique_runs == len(manifest)
              and set(counts) == {"independent", "gilbert_elliott"})
    report = [
        "# Linux Testbed Dataset Validation", "",
        f"Status: **{'PASSED' if status else 'FAILED'}**", "",
        f"Synthetic source rows: {len(source_rows)}",
        f"Selected scenarios: {len(scenarios)}",
        f"Planned executions: {len(manifest)}",
        f"Unique run IDs: {unique_runs}",
        f"Repetitions per scenario/profile/mechanism: {REPETITIONS}",
        f"Loss-model coverage: {dict(counts)}", "",
        "Provenance rule: scenario inputs are `simulation_derived`; only records",
        "captured by the Linux runner may be labelled `testbed_measured`.", "",
        "The assumed crypto profile file is not admissible as final measured evidence.",
        "It must be replaced by qlog/pcap-derived values in `measured_crypto_profiles.csv`.",
    ]
    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    with open(REPORT, "w", encoding="utf-8") as handle:
        handle.write("\n".join(report) + "\n")
    if not status:
        raise RuntimeError("testbed dataset validation failed")
    print(f"[OK] {len(scenarios)} scenarios and {len(manifest)} planned runs written to {OUT_DIR}")


if __name__ == "__main__":
    main()
