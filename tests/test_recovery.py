# -*- coding: utf-8 -*-
"""
test_recovery.py
================
Tests recovery behavior and scheduler priority on drop scenarios.
"""

from traceflight.transport import Simulator

def test_controlled_loss_scenarios():
    path = {
        "rtt_median_ms": 40.0, "rtt_p95_ms": 44.0, "jitter_ms": 0.0,
        "loss_rate": 0.0, "mtu_est_bytes": 1200, "bandwidth_mbps": 100.0,
        "queue_capacity_bytes": 102400
    }
    
    # In this test, we verify that in case of packet loss, the TRACE-FLIGHT scheduler
    # makes a scheduling decision based on dependency-aware priority.
    # Let's create a simulator, trigger a flight transmission, and manually drop
    # specific ranges to verify the recovery selection.
    sim = Simulator(path, profile_id="P2", seed=42)
    sim.active_scheduler = "TRACE-FLIGHT"
    
    # Populate timeline and manually simulate lost packet
    # A server packet carrying ServerHello and Finished.
    # If ServerHello is lost, the dependency graph prioritizes it because
    # everything else depends on ServerHello.
    from traceflight.models import Packet
    p1 = Packet("pkt_test_1", "server", 150, [("ServerHello", 0, 150)])
    p2 = Packet("pkt_test_2", "server", 142, [("Finished", 0, 142)])
    
    sim.unacked_packets[p1.packet_id] = p1
    sim.unacked_packets[p2.packet_id] = p2
    
    # We call recovery selection
    probe = sim._select_recovery_segment([p1, p2])
    
    # ServerHello should be prioritized because it has higher dependency gain
    assert probe is not None
    assert probe[0] == "ServerHello"
