#!/usr/bin/env python3
"""TRACE-FLIGHT EC2 testbed client runner.

Usage: sudo python3 run_client.py <server_ip> <client_name> <rtts_csv> <reps> <out.csv>

For each emulated path (RTT x loss), applies netem on this host for traffic
to/from the server, then runs every (configuration, mechanism, repetition)
in random order.  Each run is a fresh ngtcp2 client process; the patched
client prints the handshake time and the size of its first flight.

Mechanisms are expressed as the number of client Initial datagrams
(each >= 1,200 bytes on the wire):
  B1        native ClientHello, no padding
  B3        3 datagrams (3,600 bytes)
  A1        ceil(ceil(W_s / 3) / 1200) datagrams, W_s from the measured flight
  cold      the A1 count for the largest measured flight (M4)
Padding for n datagrams is calibrated once per configuration by searching the
smallest ClientHello extension size that makes the real client emit n
datagrams.
"""
import csv
import math
import os
import random
import subprocess
import sys
import time

SERVER, NAME, RTTS, REPS, OUT = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5]
RTT_LIST = [int(x) for x in RTTS.split(",")]
LOSSES = [0.0, 1.0, 3.0]
HOME = os.path.expanduser("~ubuntu")
CLIENT = f"{HOME}/pq/src/ngtcp2/examples/osslclient"
NETEM = f"{HOME}/netem.sh"
TIMEOUT_S = 3.0
MTU, HDR = 1200, 60

# config -> (port, group, measured server flight incl. transport-parameter allowance)
# M3L: ML-KEM-768 with an ML-DSA-44 leaf only (intermediate suppressed or
# cached), measured flight minus the intermediate certificate entry
# (4,306 B DER + 5 B framing).  Added after the pilot showed that the full
# ML-DSA-44 flight exceeds the real 12,000-byte initial congestion window.
CONFIGS = {
    "M3L": (4433, "MLKEM768", 12335 - 4311),
    "M1": (4434, "X25519MLKEM768", 2824),
    "M3": (4435, "MLKEM768", 12335),
    "M4": (4436, "MLKEM1024", 16762),
}


def dgrams_for_flight(b_s):
    w_s = b_s + math.ceil(b_s / (MTU - HDR)) * HDR
    return math.ceil(math.ceil(w_s / 3) / MTU)


def run_once(cfg, pad):
    port, group, _ = CONFIGS[cfg]
    env = dict(os.environ, TF_CH_PAD=str(pad))
    t = time.time()
    try:
        p = subprocess.run([CLIENT, "-q", "--groups", group, SERVER, str(port)],
                           env=env, capture_output=True, text=True, timeout=TIMEOUT_S)
        out = p.stdout
        rc = p.returncode
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
        rc = "timeout"
    rec = {"handshake_ms": "", "first_flight_bytes": "", "first_flight_dgrams": ""}
    for line in out.splitlines():
        if line.startswith("TF_RESULT"):
            for kv in line.split()[1:]:
                k, v = kv.split("=")
                rec[k] = v
    rec["exit"] = rc
    rec["wall_s"] = round(time.time() - t, 3)
    return rec


def calibrate():
    """Smallest padding that yields n datagrams, per configuration (no netem)."""
    subprocess.run(["bash", NETEM, "clear"], check=True)
    table = {}
    for cfg in CONFIGS:
        table[cfg] = {}
        for pad in [0] + list(range(100, 7001, 100)):
            r = run_once(cfg, pad)
            n = int(r["first_flight_dgrams"]) if r["first_flight_dgrams"] else None
            if n is not None and n not in table[cfg]:
                table[cfg][n] = (pad, int(r["first_flight_bytes"]))
        print("calibration", cfg, table[cfg], flush=True)
    return table


def main():
    cal = calibrate()
    native = {c: min(cal[c]) for c in CONFIGS}
    cold_n = dgrams_for_flight(max(v[2] for v in CONFIGS.values()))
    plan = {}
    for c, (_, _, b_s) in CONFIGS.items():
        targets = {"B1": native[c], "B3": max(native[c], 3),
                   "A1": max(native[c], dgrams_for_flight(b_s)),
                   "cold": max(native[c], cold_n)}
        plan[c] = {m: (n, cal[c][n][0] if n in cal[c] else None) for m, n in targets.items()}
    print("plan", plan, flush=True)
    fields = ["client", "rtt_ms", "loss_pct", "config", "mechanism", "rep", "target_dgrams", "pad",
              "handshake_ms", "first_flight_bytes", "first_flight_dgrams", "exit", "wall_s", "unix_time"]
    new = not os.path.exists(OUT)
    f = open(OUT, "a", newline="")
    w = csv.DictWriter(f, fieldnames=fields)
    if new:
        w.writeheader()
    scenarios = [(r, l) for r in RTT_LIST for l in LOSSES]
    random.Random(f"{NAME}-order").shuffle(scenarios)
    for rtt, loss in scenarios:
        subprocess.run(["bash", NETEM, SERVER, str(rtt), str(loss)], check=True)
        jobs = [(c, m, i) for c in CONFIGS for m in plan[c] for i in range(REPS)]
        random.Random(f"{NAME}-{rtt}-{loss}").shuffle(jobs)
        t0 = time.time()
        for c, m, i in jobs:
            n, pad = plan[c][m]
            if pad is None:
                continue
            r = run_once(c, pad)
            w.writerow({"client": NAME, "rtt_ms": rtt, "loss_pct": loss, "config": c, "mechanism": m,
                        "rep": i, "target_dgrams": n, "pad": pad, "unix_time": int(time.time()), **r})
        f.flush()
        print(f"scenario rtt={rtt} loss={loss} done in {time.time() - t0:.0f}s", flush=True)
    subprocess.run(["bash", NETEM, "clear"], check=True)
    f.close()
    print("ALL DONE", flush=True)


if __name__ == "__main__":
    main()
