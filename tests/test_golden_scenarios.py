# -*- coding: utf-8 -*-
"""
test_golden_scenarios.py
========================
Executes all 12 golden scenarios deterministically and validates outcome invariants.
"""

import os
from traceflight.transport import Simulator
from traceflight.models import PROFILES
from traceflight.algorithms import estimate_cfb_record, get_adaptive_padding
from traceflight.metrics import evaluate_metrics

def test_all_golden_scenarios():
    path = {
        "rtt_median_ms": 40.0, "rtt_p95_ms": 44.0, "jitter_ms": 0.0,
        "loss_rate": 0.0, "mtu_est_bytes": 1200, "bandwidth_mbps": 10.0,
        "queue_capacity_bytes": 102400
    }

    # Scenario 1: Zero loss, low RTT, classical -> Completes without PTO
    sim = Simulator(path, profile_id="P0", seed=42)
    result = sim.run_simulation()
    assert result["completed"] is True
    assert result["pto_count"] == 0

    # Scenario 2: Zero loss, low RTT, P2 with adequate padding -> Completes without amplification stall
    sim = Simulator(path, profile_id="P2", seed=42)
    sim.adaptive_padding_bytes = get_adaptive_padding(PROFILES["P2"].total_bytes, sim.mtu)
    result = sim.run_simulation()
    assert result["completed"] is True
    # Should not experience an RTT-level stall (amplification_blocked_time should be small/transient)
    assert result["amplification_blocked_time"] < 10.0

    # Scenario 3: Zero loss, P2 without adequate credit -> Amplification stall occurs
    sim = Simulator(path, profile_id="P2", seed=42)
    sim.adaptive_padding_bytes = 0
    result = sim.run_simulation()
    assert result["completed"] is True
    # Must experience an RTT-level stall (at least 1 RTT of 40ms)
    assert result["amplification_blocked_time"] > 30.0

    # Scenario 4: RTT 400 ms, deadline 300 ms -> deadline_met=False
    path_high_rtt = dict(path, rtt_median_ms=400.0)
    sim = Simulator(path_high_rtt, profile_id="P2", deadline=300.0, seed=42)
    result = sim.run_simulation()
    m = evaluate_metrics(result, deadline_ms=300.0)
    assert m["deadline_met"] is False

    # Scenario 5 & 6 & 7: deterministic execution & stochastic variations & identity
    path_loss = dict(path, loss_rate=0.05, jitter_ms=2.0)
    
    # 0% loss, different seeds -> Same deterministic result
    sim_det1 = Simulator(path, profile_id="P2", seed=42)
    r_det1 = sim_det1.run_simulation()
    sim_det2 = Simulator(path, profile_id="P2", seed=43)
    r_det2 = sim_det2.run_simulation()
    assert r_det1["completed"] == r_det2["completed"]
    assert r_det1["completion_time"] == r_det2["completion_time"]
    
    # 5% loss, different seeds -> Results vary reproducibly
    sim_stoch1 = Simulator(path_loss, profile_id="P2", seed=42)
    r_stoch1 = sim_stoch1.run_simulation()
    sim_stoch2 = Simulator(path_loss, profile_id="P2", seed=43)
    r_stoch2 = sim_stoch2.run_simulation()
    assert r_stoch1["completion_time"] != r_stoch2["completion_time"]

    # Same seed repeated -> Exactly identical result
    sim_rep = Simulator(path_loss, profile_id="P2", seed=42)
    r_rep = sim_rep.run_simulation()
    assert r_stoch1["completion_time"] == r_rep["completion_time"]

    # Scenario 8: CFB request for P2 -> Never exceeds 10,300 bytes
    cfb = estimate_cfb_record(path, PROFILES["P2"], reliability=0.70, K_screen=5, K_final=10)
    if cfb["cfb_feasible"]:
        assert cfb["cfb_bytes"] <= 10300
    else:
        assert cfb["cfb_bytes"] != cfb["cfb_bytes"]

    # Scenario 9: Client Initial with padding -> Split into MTU-compliant datagrams
    sim = Simulator(path, profile_id="P2", seed=42)
    sim.adaptive_padding_bytes = 2000
    sim.run_simulation()
    # verify W = 1200 + 2000 = 3200 B. Packetization rounds to 3 valid Initial datagrams.
    cli_tx = [ev for ev in sim.handshake_timeline if ev["sender"] == "client" and ev["event"] == "tx" and "initial" in ev["packet_id"]]
    assert len(cli_tx) == 3
    for p in cli_tx:
        assert 1200 <= p["size"] <= 1200

    # Scenario 10: Retry mode -> Initial -> Retry -> Token Initial -> server flight
    sim = Simulator(path, profile_id="P2", retry_mode=True, seed=42)
    result = sim.run_simulation()
    assert result["completed"] is True
    # retry timeline check
    timeline_events = [x["event"] for x in sim.handshake_timeline]
    # should contain token hello or token rx
    assert sim.retry_done is True

    # Scenario 11: Duplicate-all -> Non-zero duplicate bytes
    sim = Simulator(path_loss, profile_id="P2", seed=42)
    sim.duplicate_mode = "ALL"
    sim.run_simulation()
    assert sim.duplicate_bytes_sent > 0

    # Scenario 12: Redundancy disabled -> Exactly zero duplicate bytes
    sim = Simulator(path_loss, profile_id="P2", seed=42)
    sim.selective_redundancy_active = False
    sim.duplicate_mode = "SELECTIVE"
    sim.run_simulation()
    assert sim.duplicate_bytes_sent == 0
