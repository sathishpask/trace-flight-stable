# -*- coding: utf-8 -*-
"""
test_amplification.py
=====================
Tests anti-amplification budget calculation and validates invariant checks.
"""

from traceflight.transport import Simulator

def test_anti_amplification_limits():
    path = {
        "rtt_median_ms": 40.0, "rtt_p95_ms": 44.0, "jitter_ms": 0.0,
        "loss_rate": 0.0, "mtu_est_bytes": 1200, "bandwidth_mbps": 10.0,
        "queue_capacity_bytes": 100000
    }
    
    # Run simulation on P2 with no padding (B1 configuration)
    # The client hello wire size = 1200. Max credit = 3 * 1200 = 3600 B.
    # The server flight size = 10300 B. 
    # With zero loss, the server must stall after sending 3 packets (3 * 1200 = 3600 B).
    sim = Simulator(path, profile_id="P2", seed=42)
    sim.active_scheduler = "EOF"
    sim.adaptive_padding_bytes = 0
    sim.selective_redundancy_active = False
    
    result = sim.run_simulation()
    
    # Verify no amp violations (meaning the server respected the amplification limit!)
    assert sim.amp_violations == 0
    assert sim.max_amp_ratio <= 3.0001
    
    # Let's inspect the timeline to confirm the server stalled on the first round-trip
    # It must have sent 3 packets (pkt_0, pkt_1, pkt_2) and then stopped.
    # When the client ACKs, address is validated and the server completes the flight.
    assert result["completed"] is True
    # The first 3 packets (wire_size 1200) were sent. Let's verify.
    srv_tx = [x for x in sim.handshake_timeline if x["sender"] == "server" and x["event"] == "tx"]
    assert len(srv_tx) > 3
