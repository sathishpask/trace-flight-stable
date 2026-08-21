# -*- coding: utf-8 -*-
"""
run_realworld_validation.py
===========================
Runs a non-scientific IID-reference/loopback-UDP diagnostic.

This script is excluded from the manuscript evidence and main pipeline because
it is not a QUIC implementation or an external-network testbed.
"""

import sys
import os
import json

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from traceflight.theory_model import analytical_completion_probability, calculate_optimal_padding
from experiments.testbed_netem import run_socket_flight_test
from traceflight.models import PROFILES

def run_trifold_experiment():
    print("=" * 70)
    print(" TRACE-FLIGHT DIAGNOSTIC (IID reference vs. loopback UDP micro-check) ")
    print("=" * 70)

    profiles = ["P0", "P1", "P2", "P3"]
    loss_rates = [0.0, 0.01, 0.05]
    rtt_ms = 40.0
    deadline_ms = 300.0
    num_trials = 20

    results = []

    for prof_id in profiles:
        prof = PROFILES[prof_id]
        flight_bytes = prof.total_bytes
        pad_bytes = calculate_optimal_padding(flight_bytes)

        for loss in loss_rates:
            # 1. Theoretical DCR
            dcr_theory = analytical_completion_probability(
                flight_bytes=flight_bytes,
                mtu=1420,
                rtt_ms=rtt_ms,
                loss_rate=loss,
                deadline_ms=deadline_ms,
                client_padding=pad_bytes
            )

            # 2. Socket Testbed DCR
            socket_successes = 0
            for seed in range(num_trials):
                res = run_socket_flight_test(
                    server_flight_bytes=flight_bytes,
                    client_padding_bytes=pad_bytes,
                    rtt_ms=rtt_ms,
                    loss_rate=loss,
                    deadline_ms=deadline_ms,
                    seed=seed
                )
                if res["deadline_met"]:
                    socket_successes += 1
            
            dcr_socket = socket_successes / num_trials

            entry = {
                "profile": prof_id,
                "flight_bytes": flight_bytes,
                "padding_bytes": pad_bytes,
                "loss_rate": loss,
                "rtt_ms": rtt_ms,
                "dcr_theory": round(dcr_theory * 100, 2),
                "dcr_socket": round(dcr_socket * 100, 2),
            }
            results.append(entry)
            print(f"[{prof_id}] Loss={loss*100:.1f}% | Bytes={flight_bytes} | Pad={pad_bytes}B -> Theory DCR: {entry['dcr_theory']}%, Socket DCR: {entry['dcr_socket']}%")

    output_path = os.path.join(os.path.dirname(__file__), "results", "trifold_validation.json")
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(results, f, indent=2)

    print("\n[SUCCESS] Tri-fold validation complete. Results written to:", output_path)

if __name__ == "__main__":
    run_trifold_experiment()
