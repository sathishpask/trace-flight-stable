# -*- coding: utf-8 -*-
"""Non-oracle adaptive Initial-flight budgeting study (revision, R1.2 / R2.3).

A1 in the main sweep sizes the client Initial flight from the *true* server
cryptographic-flight size B_s and the *true* path MTU.  A new client knows
neither before its first transmission.  This sweep replaces both with
quantities a client could actually hold:

* ``N-err{+/-x}``: a cached estimate B_hat = B_s * (1 + x) from a prior
  connection, with signed relative error x, and an assumed MTU of 1,200 bytes
  (the QUIC minimum; no path-MTU knowledge before the first flight).
  ``N-err+0`` therefore isolates the value of MTU knowledge alone.
* ``N-worst``: cold start without a cache.  The client budgets for the largest
  flight in the deployment profile set (P3) with an assumed 1,200-byte MTU.

Everything else (scheduler, redundancy, Retry) matches A1.  Rows reuse the
main-sweep seeds, so every row is paired with the corresponding A1/B1/B3 row
by (path_id, profile_id, simulation_seed).

The ClientHello gate (``Simulator.require_client_hello``) is on by default,
so the default output pairs with the main sweep.  ``--realistic-ch`` re-runs
the eight main mechanisms *and* the variants with the realistic per-profile
ClientHello (two Initial datagrams for P1-P3, see run_revision_sensitivity)
into a self-contained ``nonoracle_realistic_ch.csv``.
"""

import csv
import multiprocessing
import os
import sys
import time

import pandas as pd

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from experiments.common import DEADLINE_MS, MECHANISMS, REQUIRED_RESULT_FIELDS, run_one_simulation
from traceflight.algorithms import get_adaptive_padding, get_required_client_wire_bytes
from traceflight.models import PROFILES

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATASET_PATH = os.path.join(BASE_DIR, "dataset", "synthetic_paths.csv")
RESULTS_DIR = os.path.join(BASE_DIR, "results")
OUT_PATH = os.path.join(RESULTS_DIR, "nonoracle_padding.csv")
OUT_PATH_CH = os.path.join(RESULTS_DIR, "nonoracle_realistic_ch.csv")

N_PATHS = 500
N_SEEDS = 10          # identical to run_full.py
SEED_BASE = 400000          # identical to run_full.py -> paired with main sweep
ASSUMED_MTU = 1200
RELATIVE_ERRORS = [-0.50, -0.25, -0.10, 0.0, 0.10, 0.25, 0.50]
WORST_CASE_BYTES = max(p.total_bytes for p in PROFILES.values())

EXTRA_FIELDS = ["variant", "assumed_server_bytes", "assumed_mtu", "relative_error"]


def variant_label(err):
    return f"N-err{int(round(err * 100)):+d}"


def variants_for(profile_total):
    out = []
    for err in RELATIVE_ERRORS:
        out.append((variant_label(err), max(1, int(round(profile_total * (1.0 + err)))), err))
    out.append(("N-worst", WORST_CASE_BYTES, WORST_CASE_BYTES / profile_total - 1.0))
    return out


def nonoracle_config(assumed_bytes, assumed_mtu=ASSUMED_MTU):
    """A1 configuration computed from client-side estimates instead of truth."""
    return {
        "scheduler": "DEFAULT",
        "padding_policy": "adaptive-three-times-budget-estimated",
        "padding_payload_bytes": get_adaptive_padding(assumed_bytes, assumed_mtu),
        "required_client_wire_bytes": get_required_client_wire_bytes(assumed_bytes, assumed_mtu),
        "retry_mode": False,
        "selective_redundancy": False,
        "duplicate_mode": "SELECTIVE",
        "redundancy_cap": 0.25,
    }


def _run(task):
    path_row, profile_id, label, assumed_bytes, err, seed, require_ch = task
    opts = None
    if require_ch:
        from experiments.run_revision_sensitivity import CLIENT_HELLO_BYTES
        opts = {"client_hello_crypto_bytes": CLIENT_HELLO_BYTES[profile_id]}
    if assumed_bytes is None:  # main-sweep mechanism, canonical config
        row = run_one_simulation(path_row, profile_id, label, seed, None, SEED_BASE,
                                 DEADLINE_MS, sim_options=opts)
        row.update({"variant": label, "assumed_server_bytes": "",
                    "assumed_mtu": "", "relative_error": ""})
        return row
    row = run_one_simulation(path_row, profile_id, label, seed, None, SEED_BASE,
                             DEADLINE_MS, config=nonoracle_config(assumed_bytes),
                             sim_options=opts)
    row.update({"variant": label, "assumed_server_bytes": assumed_bytes,
                "assumed_mtu": ASSUMED_MTU, "relative_error": round(err, 6)})
    return row


def build_tasks(paths, require_ch=False):
    tasks = []
    for path_row in paths.to_dict("records"):
        for profile_id, profile in PROFILES.items():
            variants = variants_for(profile.total_bytes)
            if require_ch:
                variants = [(m, None, None) for m in MECHANISMS] + variants
            for label, assumed, err in variants:
                for seed in range(N_SEEDS):
                    tasks.append((path_row, profile_id, label, assumed, err, seed, require_ch))
    return tasks


def main():
    require_ch = "--realistic-ch" in sys.argv[1:]
    out_path = OUT_PATH_CH if require_ch else OUT_PATH
    os.makedirs(RESULTS_DIR, exist_ok=True)
    paths = pd.read_csv(DATASET_PATH).head(N_PATHS)
    tasks = build_tasks(paths, require_ch)
    print(f"[INFO] Running {len(tasks)} simulations (realistic_ch={require_ch})", flush=True)
    t0 = time.time()
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=REQUIRED_RESULT_FIELDS + EXTRA_FIELDS)
        writer.writeheader()
        with multiprocessing.Pool(max(1, multiprocessing.cpu_count() - 1)) as pool:
            for row in pool.imap_unordered(_run, tasks, chunksize=128):
                writer.writerow(row)
    print(f"[SUCCESS] {out_path} ({time.time() - t0:.1f}s)", flush=True)


if __name__ == "__main__":
    main()
