# -*- coding: utf-8 -*-
"""Revision sensitivity studies (R1.4 realistic ClientHello, R1.5 compression).

Study ``ch`` (Reviewer 1.4): every mechanism is re-run with a per-profile
ClientHello size instead of the 1,200-byte single-datagram minimum.  The
ClientHello CRYPTO payload is a 300-byte base (SNI, ALPN, QUIC transport
parameters, other extensions; an assumption) plus the client key share:
P-256 65 B, ML-KEM-768 encapsulation key 1,184 B, ML-KEM-1024 1,568 B
(FIPS 203).  PQ ClientHellos therefore span two Initial datagrams, the
realistic default flight is ~2,400 wire bytes, and the server needs both
datagrams before it responds.

Study ``cert`` (Reviewer 1.5): the Certificates range of P1-P3 is shrunk by
10, 25, and 50 percent, which reduces the true server flight B_s, and B1, B2,
B3, A1, and A3 are re-run on the smaller flights.  ML-DSA keys and signatures
are high-entropy, so RFC 8879 compression of a PQ chain is expected near the
low end.  50 percent stands for chain suppression or caching of intermediates.

All rows reuse the main-sweep seeds and paths, so comparisons are paired.

    python -m experiments.run_revision_sensitivity ch
    python -m experiments.run_revision_sensitivity cert
    python -m experiments.run_revision_sensitivity certch   # cert + realistic ClientHello
    python -m experiments.run_revision_sensitivity analyze
"""

import csv
import multiprocessing
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from experiments.common import DEADLINE_MS, REQUIRED_RESULT_FIELDS, run_one_simulation
from traceflight.models import PROFILES, HandshakeProfile

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RESULTS_DIR = os.path.join(BASE_DIR, "results")
DATASET_PATH = os.path.join(BASE_DIR, "dataset", "synthetic_paths.csv")
CH_OUT = os.path.join(RESULTS_DIR, "revision_realistic_clienthello.csv")
CERT_OUT = os.path.join(RESULTS_DIR, "revision_cert_compression.csv")
CERT_CH_OUT = os.path.join(RESULTS_DIR, "revision_cert_compression_realistic_ch.csv")

N_PATHS, N_SEEDS, SEED_BASE = 500, 10, 400000
KEY = ["path_id", "profile_id", "simulation_seed"]

CH_BASE_BYTES = 300
CLIENT_HELLO_BYTES = {
    "P0": CH_BASE_BYTES + 65,            # P-256 key share
    "P1": CH_BASE_BYTES + 65 + 1184,     # P-256 + ML-KEM-768 hybrid key share
    "P2": CH_BASE_BYTES + 1184,          # ML-KEM-768 key share
    "P3": CH_BASE_BYTES + 1568,          # ML-KEM-1024 key share
}
CH_MECHANISMS = ["B1", "B2", "B3", "B4", "B5", "A1", "A2", "A3"]

CERT_REDUCTIONS = [0.10, 0.25, 0.50]
CERT_PROFILES = ["P1", "P2", "P3"]
CERT_MECHANISMS = ["B1", "B2", "B3", "A1", "A3"]


def compressed_profile_id(base_id, reduction):
    return f"{base_id}-c{int(round(reduction * 100))}"


def _register_compressed_profiles():
    for base_id in CERT_PROFILES:
        base = PROFILES[base_id]
        for red in CERT_REDUCTIONS:
            pid = compressed_profile_id(base_id, red)
            if pid in PROFILES:
                continue
            sizes = {r.range_id: (int(round(r.size * (1 - red))) if r.range_id == "Certificates" else r.size)
                     for r in base.ranges}
            p = HandshakeProfile(pid, f"{base.name} (cert -{int(red * 100)}%)", sum(sizes.values()))
            for r in base.ranges:
                p.add_range(r.range_id, sizes[r.range_id], list(r.dependencies))
            PROFILES[pid] = p


_register_compressed_profiles()  # module level: runs in every worker process


def _run(task):
    study, path_row, profile_id, mech, seed, extra = task
    base_id = profile_id.split("-")[0]
    opts = ({"client_hello_crypto_bytes": CLIENT_HELLO_BYTES[base_id]}
            if study in ("ch", "certch") else None)
    row = run_one_simulation(path_row, profile_id, mech, seed, None, SEED_BASE, DEADLINE_MS,
                             sim_options=opts)
    row.update(extra)
    return row


def _sweep(study):
    paths = pd.read_csv(DATASET_PATH).head(N_PATHS).to_dict("records")
    tasks = []
    if study == "ch":
        out, extra_fields = CH_OUT, ["client_hello_crypto_bytes"]
        for p in paths:
            for prof in ["P0", "P1", "P2", "P3"]:
                for m in CH_MECHANISMS:
                    for s in range(N_SEEDS):
                        tasks.append((study, p, prof, m, s,
                                      {"client_hello_crypto_bytes": CLIENT_HELLO_BYTES[prof]}))
    else:
        out = CERT_CH_OUT if study == "certch" else CERT_OUT
        extra_fields = ["base_profile", "cert_reduction", "server_flight_bytes"]
        for p in paths:
            for base in CERT_PROFILES:
                for red in CERT_REDUCTIONS:
                    pid = compressed_profile_id(base, red)
                    for m in CERT_MECHANISMS:
                        for s in range(N_SEEDS):
                            tasks.append((study, p, pid, m, s, {
                                "base_profile": base, "cert_reduction": red,
                                "server_flight_bytes": PROFILES[pid].total_bytes}))
    print(f"[INFO] {study}: {len(tasks)} simulations", flush=True)
    t0 = time.time()
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=REQUIRED_RESULT_FIELDS + extra_fields)
        w.writeheader()
        with multiprocessing.Pool(max(1, multiprocessing.cpu_count() - 1)) as pool:
            for row in pool.imap_unordered(_run, tasks, chunksize=128):
                w.writerow(row)
    print(f"[SUCCESS] {out} ({time.time() - t0:.1f}s)", flush=True)


# ----------------------------------------------------------------- analysis

def _bool(s):
    return s.astype(str).str.lower().isin(["true", "1", "yes"])


def _cluster(diff, clusters, reps=2000, seed=12345):  # shared with analyze_results
    g = pd.DataFrame({"c": clusters, "d": diff}).groupby("c")["d"].agg(["sum", "count"])
    sums, cnt = g["sum"].to_numpy(), g["count"].to_numpy()
    idx = np.random.default_rng(seed).integers(0, len(g), size=(reps, len(g)))
    boot = sums[idx].sum(1) / cnt[idx].sum(1)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return 100 * diff.mean(), 100 * lo, 100 * hi


def _paired(df, a, b, group_cols=()):
    w = df.pivot_table(index=list(group_cols) + KEY, columns="mechanism", values="deadline_met").reset_index()
    d = (w[a] - w[b]).to_numpy(dtype=float)
    return _cluster(d, w["path_id"].to_numpy())


def analyze():
    pd.set_option("display.width", 250)
    if os.path.exists(CH_OUT):
        ch = pd.read_csv(CH_OUT)
        ch["deadline_met"] = _bool(ch["deadline_met"]).astype(float)
        main = pd.read_csv(os.path.join(RESULTS_DIR, "pq_flighttrace.csv"))
        main["deadline_met"] = _bool(main["deadline_met"]).astype(float)
        rows = []
        for m in CH_MECHANISMS:
            s = ch[ch.mechanism == m]
            rec = {"mechanism": m, "dcr_pct": 100 * s.deadline_met.mean(),
                   "dcr_main_pct": 100 * main[main.mechanism == m].deadline_met.mean(),
                   "client_wire_bytes": s.actual_client_initial_wire_bytes.mean()}
            for p, sp in s.groupby("profile_id"):
                rec[f"dcr_{p}"] = 100 * sp.deadline_met.mean()
            rows.append(rec)
        summ = pd.DataFrame(rows)
        comps = []
        for a, b in [("A1", "B1"), ("A3", "B1"), ("B3", "B1"), ("A1", "B3"), ("A3", "A1"), ("A2", "B1")]:
            dm, lo, hi = _paired(ch, a, b)
            comps.append({"comparison": f"{a}_vs_{b}", "diff_pp": dm, "ci_low": lo, "ci_high": hi})
            for p in ["P1", "P2", "P3"]:
                dm, lo, hi = _paired(ch[ch.profile_id == p], a, b)
                comps.append({"comparison": f"{a}_vs_{b}_{p}", "diff_pp": dm, "ci_low": lo, "ci_high": hi})
        comps = pd.DataFrame(comps)
        summ.to_csv(os.path.join(RESULTS_DIR, "revision_realistic_clienthello_summary.csv"), index=False)
        comps.to_csv(os.path.join(RESULTS_DIR, "revision_realistic_clienthello_paired.csv"), index=False)
        print("=== Realistic ClientHello (R1.4) ===")
        print(summ.round(3).to_string(index=False))
        print(comps.round(3).to_string(index=False))
    _analyze_cert(CERT_OUT, os.path.join(RESULTS_DIR, "pq_flighttrace.csv"),
                  "revision_cert_compression_summary.csv",
                  "Certificate compression (R1.5), single 1,200-byte Initial ClientHello")
    _analyze_cert(CERT_CH_OUT, CH_OUT,
                  "revision_cert_compression_realistic_ch_summary.csv",
                  "Certificate compression (R1.5), realistic two-datagram PQ ClientHello")


def _analyze_cert(path, zero_path, summary_name, title):
    if not os.path.exists(path):
        return
    ce = pd.read_csv(path)
    ce["deadline_met"] = _bool(ce["deadline_met"]).astype(float)
    zero = pd.read_csv(zero_path)
    zero = zero[zero.profile_id.isin(CERT_PROFILES) & zero.mechanism.isin(CERT_MECHANISMS)].copy()
    zero["deadline_met"] = _bool(zero["deadline_met"]).astype(float)
    zero["base_profile"], zero["cert_reduction"] = zero["profile_id"], 0.0
    ce = pd.concat([zero, ce], ignore_index=True)
    rows = []
    for red, s in ce.groupby("cert_reduction"):
        rec = {"cert_reduction": red}
        for m in CERT_MECHANISMS:
            rec[f"dcr_{m}"] = 100 * s[s.mechanism == m].deadline_met.mean()
        rec["B1_client_bytes"] = s[s.mechanism == "B1"].actual_client_initial_wire_bytes.mean()
        rec["A1_client_bytes"] = s[s.mechanism == "A1"].actual_client_initial_wire_bytes.mean()
        for a, b in [("A1", "B1"), ("A1", "B3"), ("B3", "B1")]:
            dm, lo, hi = _paired(s.assign(profile_id=s["base_profile"]), a, b)
            rec[f"{a}_vs_{b}"] = dm
            rec[f"{a}_vs_{b}_ci"] = f"[{lo:.3f}, {hi:.3f}]"
        for p in CERT_PROFILES:
            sp = s[s.base_profile == p]
            dm, lo, hi = _paired(sp.assign(profile_id=sp["base_profile"]), "A1", "B1")
            rec[f"A1_vs_B1_{p}"] = f"{dm:.2f} [{lo:.2f}, {hi:.2f}]"
        rows.append(rec)
    out = pd.DataFrame(rows)
    out.to_csv(os.path.join(RESULTS_DIR, summary_name), index=False)
    print(f"=== {title} ===")
    print(out.round(3).to_string(index=False))

if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "analyze"
    if arg in ("ch", "cert", "certch"):
        _sweep(arg)
    elif arg == "all":
        _sweep("ch"); _sweep("cert"); _sweep("certch"); analyze()
    else:
        analyze()
