#!/usr/bin/env python3
"""Append one attempted run without inventing measured values."""
import csv
import fcntl
import json
import os
import sys
import hashlib
from datetime import datetime, timezone

root, run_json = sys.argv[1:]
with open(run_json, encoding="utf-8") as f:
    run = json.load(f)

manifest_path = os.path.join(root, "testbed", "dataset", "run_manifest.csv")
scenario_path = os.path.join(root, "testbed", "dataset", "testbed_scenarios.csv")
output_path = os.path.join(root, "testbed", "dataset", "measured_connections.csv")

with open(manifest_path, newline="", encoding="utf-8") as f:
    manifest = next(r for r in csv.DictReader(f) if r["run_id"] == run["run_id"])
with open(scenario_path, newline="", encoding="utf-8") as f:
    scenario = next(r for r in csv.DictReader(f) if r["scenario_id"] == manifest["scenario_id"])
with open(output_path, newline="", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    fields = reader.fieldnames
    if any(existing["run_id"] == run["run_id"] for existing in reader):
        raise SystemExit(f"duplicate measured run_id refused: {run['run_id']}")

row = {key: "" for key in fields}
lock_path = os.path.join(root, "testbed", "software_lock.json")
with open(lock_path, "rb") as f:
    lock_hash = hashlib.sha256(f.read()).hexdigest()
row.update({
    "run_id": manifest["run_id"], "run_order": manifest["run_order"],
    "block_id": manifest["block_id"], "scenario_id": manifest["scenario_id"],
    "profile_id": manifest["profile_id"], "mechanism_id": manifest["mechanism_id"],
    "repetition": manifest["repetition"], "testbed_seed": manifest["testbed_seed"],
    "source_type": "testbed_measured", "execution_status": run["status"],
    "failure_reason": run.get("failure_reason", ""), "client_host": "trace-client",
    "server_host": "trace-server", "router_host": "trace-router",
    "started_utc": run["started_utc"], "deadline_ms": manifest["deadline_ms"],
    "software_lock_sha256": lock_hash,
    "configured_rtt_ms": scenario["configured_rtt_ms"],
    "configured_jitter_ms": scenario["configured_jitter_ms"],
    "configured_loss_rate": scenario["configured_loss_rate"],
    "configured_loss_model": scenario["configured_loss_model"],
    "configured_bandwidth_mbps": scenario["configured_bandwidth_mbps"],
    "configured_mtu_bytes": scenario["configured_mtu_bytes"],
    "qlog_path": run.get("qlog_path", ""), "pcap_path": run.get("pcap_path", ""),
    "keylog_path": run.get("keylog_path", ""),
    "stdout_log_path": run.get("stdout_log_path", ""),
    "stderr_log_path": run.get("stderr_log_path", ""),
})

# Import only explicitly named measurements emitted by the instrumented QUIC
# endpoints. Unknown keys are ignored; missing keys stay empty rather than being
# inferred from configured path values.
allowed = {
    "observed_rtt_median_ms", "observed_rtt_p95_ms", "observed_loss_rate",
    "observed_throughput_mbps", "client_initial_wire_bytes",
    "server_crypto_initial_bytes", "server_crypto_handshake_bytes",
    "server_flight_wire_bytes", "server_flight_completion_ms",
    "tls_handshake_completion_ms", "quic_handshake_confirmed_ms",
    "http3_first_byte_ms", "address_validated_ms", "amplification_blocked_ms",
    "server_prevalidation_bytes_received", "server_prevalidation_bytes_sent",
    "max_amplification_ratio", "cwnd_violation_count", "mtu_violation_count",
    "retransmitted_wire_bytes", "pto_count", "packets_lost",
    "server_flight_deadline_met", "handshake_deadline_met",
}
raw_dir = os.path.join(root, "testbed", "raw", run["run_id"])
parsed_any = False
for name in ("client-result.json", "server-result.json"):
    path = os.path.join(raw_dir, name)
    if not os.path.isfile(path):
        continue
    with open(path, encoding="utf-8") as f:
        measured = json.load(f)
    for key in allowed:
        if key in measured and measured[key] is not None:
            row[key] = measured[key]
            parsed_any = True
required = ("client_initial_wire_bytes", "server_flight_wire_bytes",
            "server_flight_completion_ms", "tls_handshake_completion_ms")
if row["execution_status"] == "captured_unparsed" and parsed_any:
    row["execution_status"] = (
        "measured_complete" if all(row[key] != "" for key in required)
        else "measured_partial"
    )

with open(output_path, "a", newline="", encoding="utf-8") as f:
    fcntl.flock(f, fcntl.LOCK_EX)
    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writerow(row)
    f.flush()
    os.fsync(f.fileno())
    fcntl.flock(f, fcntl.LOCK_UN)
