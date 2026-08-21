# -*- coding: utf-8 -*-
"""
test_packetization.py
=====================
Tests that datagram sizes are strictly <= path MTU and client Initial is correctly split.
"""

from traceflight.transport import Simulator

def test_client_initial_segmentation():
    # Setup path with 1200 MTU
    path = {
        "rtt_median_ms": 40.0, "rtt_p95_ms": 44.0, "jitter_ms": 0.0,
        "loss_rate": 0.0, "mtu_est_bytes": 1200, "bandwidth_mbps": 10.0,
        "queue_capacity_bytes": 50000
    }
    
    # Large client hello (e.g., native 1200 B + 2400 B padding)
    sim = Simulator(path, profile_id="P2", seed=42)
    sim.adaptive_padding_bytes = 2400
    sim.run_simulation()
    
    # Check that client hello was split into valid Initial datagrams
    timeline = sim.handshake_timeline
    client_tx = [ev for ev in timeline if ev["sender"] == "client" and "rx" not in ev["event"]]
    
    # Let's inspect the timeline event size and make sure none exceed MTU (1200)
    for tx in client_tx:
        assert tx["size"] <= 1200
        
    # Native 1200 B + requested 2400 B padding produces a valid 3600 B Initial flight.
    client_initial_tx = [ev for ev in timeline if ev["sender"] == "client" and ev["event"] == "tx" and ev["p_type"] == "Initial"]
    assert len(client_initial_tx) == 3
    assert all(ev["size"] >= 1200 for ev in client_initial_tx)
    assert sum(ev["size"] for ev in client_initial_tx) == 3600
    assert sim.initial_datagram_min_size_violations == 0
    assert sim.initial_datagram_mtu_violations == 0
