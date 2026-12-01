"""Replay the EC2 testbed grid in the simulator.

Same four server flights (measured M1, M3, M4 and the leaf-only M3L), the
same client Initial datagram counts per mechanism as the testbed runner
used, the same RTT x loss grid (independent loss), 1,200-byte handshake
datagrams.  Writes experiments/results/testbed_simulator_replay.csv and
prints simulator vs testbed DCR per config x mechanism x RTT.
"""
import os
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from experiments.common import run_one_simulation  # noqa: E402
from experiments.run_revision_sensitivity import (  # noqa: E402
    MEASURED_CLIENT_HELLO, measured_profile_id)
from traceflight.models import PROFILES, HandshakeProfile  # noqa: E402

RES = os.path.join(ROOT, "experiments", "results")
RTTS = [20, 60, 100, 150, 200, 300]
LOSSES = [0.0, 1.0, 3.0]
SEEDS = 100
INTERMEDIATE = 4311  # ML-DSA-44 intermediate certificate entry, bytes
# client Initial datagrams per mechanism, as calibrated on the testbed
PLAN = {"M3L": {"B1": 2, "B3": 3, "A1": 3, "cold": 5},
        "M1": {"B1": 2, "B3": 3, "A1": 2, "cold": 5},
        "M3": {"B1": 2, "B3": 3, "A1": 4, "cold": 5},
        "M4": {"B1": 2, "B3": 3, "A1": 5, "cold": 5}}


def _leaf_only_profile():
    src = PROFILES[measured_profile_id("M3")]
    p = HandshakeProfile("meas-M3L", "ML-KEM-768, ML-DSA-44 leaf only (measured - intermediate)",
                         src.total_bytes - INTERMEDIATE)
    for r in src.ranges:
        size = r.size - INTERMEDIATE if r.range_id == "Certificates" else r.size
        p.add_range(r.range_id, size, list(r.dependencies))
    PROFILES["meas-M3L"] = p
    MEASURED_CLIENT_HELLO["meas-M3L"] = MEASURED_CLIENT_HELLO[measured_profile_id("M3")]


def _config(n_dgrams):
    return {"scheduler": "DEFAULT", "padding_policy": "testbed-datagram-count",
            "initial_flight_target_wire_bytes": 1200 * n_dgrams, "padding_payload_bytes": 0,
            "retry_mode": False, "selective_redundancy": False, "duplicate_mode": "SELECTIVE",
            "redundancy_cap": 0.25}


def main():
    _leaf_only_profile()
    rows = []
    for rtt in RTTS:
        for loss in LOSSES:
            path = {"path_id": f"tb_{rtt}_{loss}", "rtt_median_ms": rtt, "rtt_p95_ms": rtt + 1,
                    "jitter_ms": 0.2, "loss_rate": loss / 100, "mtu_est_bytes": 1200,
                    "link_load_q": 0.0, "loss_model": "independent", "burst_loss_gb": 0.0,
                    "bandwidth_mbps": 1000.0, "queue_capacity_bytes": 1_000_000}
            for cfg, mechs in PLAN.items():
                pid = "meas-M3L" if cfg == "M3L" else measured_profile_id(cfg)
                for mech, n in mechs.items():
                    for s in range(SEEDS):
                        r = run_one_simulation(path, pid, mech, s, None, 777000, 300.0, config=_config(n),
                                               sim_options={"client_hello_crypto_bytes": MEASURED_CLIENT_HELLO[pid]})
                        rows.append({"config": cfg, "mechanism": mech, "rtt_ms": rtt, "loss_pct": loss,
                                     "seed": s, "deadline_met": r["deadline_met"],
                                     "completion_ms": r["completion_time_ms"]})
    sim = pd.DataFrame(rows)
    sim.to_csv(os.path.join(RES, "testbed_simulator_replay.csv"), index=False)
    tb = pd.read_csv(os.path.join(RES, "testbed_by_rtt.csv"))
    s = sim.groupby(["config", "mechanism", "rtt_ms"]).agg(sim_dcr=("deadline_met", "mean"),
                                                           sim_median_ms=("completion_ms", "median")).reset_index()
    m = s.merge(tb[["config", "mechanism", "rtt_ms", "dcr", "median_ms"]], on=["config", "mechanism", "rtt_ms"])
    m["abs_err_pp"] = 100 * (m.sim_dcr - m.dcr).abs()
    m.to_csv(os.path.join(RES, "testbed_vs_simulator.csv"), index=False)
    pd.set_option("display.width", 200)
    print(m.round(3).to_string(index=False))
    print("overall DCR  simulator %.3f  testbed %.3f  mean |err| %.2f pp  max |err| %.2f pp" % (
        m.sim_dcr.mean(), m.dcr.mean(), m.abs_err_pp.mean(), m.abs_err_pp.max()))
    # does the simulator get the round count right? (median within 25% of testbed)
    agree = ((m.sim_median_ms - m.median_ms).abs() <= 0.25 * m.median_ms).mean()
    print(f"median handshake time within 25% of testbed: {agree:.1%} of cells")


if __name__ == "__main__":
    main()
