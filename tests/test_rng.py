# -*- coding: utf-8 -*-
"""
test_rng.py
===========
Tests for private RNG isolation, deterministic execution, and random-seed independence.
"""

import random
from traceflight.transport import Simulator

def test_rng_isolation_and_determinism():
    path = {
        "rtt_median_ms": 100.0, "rtt_p95_ms": 110.0, "jitter_ms": 5.0,
        "loss_rate": 0.05, "mtu_est_bytes": 1200, "bandwidth_mbps": 10.0,
        "queue_capacity_bytes": 50000
    }
    
    # Store global random state before test
    state_before = random.getstate()
    
    # Run two simulators with the same seed
    sim1 = Simulator(path, profile_id="P2", seed=42)
    sim1.run_simulation()
    
    sim2 = Simulator(path, profile_id="P2", seed=42)
    sim2.run_simulation()
    
    # Run a third simulator with a different seed
    sim3 = Simulator(path, profile_id="P2", seed=43)
    sim3.run_simulation()
    
    # Check global state was not altered
    state_after = random.getstate()
    assert state_before == state_after
    
    # Check sim1 and sim2 are exactly identical
    assert sim1.completed == sim2.completed
    assert sim1.completion_time == sim2.completion_time
    assert sim1.total_srv_bytes_sent == sim2.total_srv_bytes_sent
    
    # Check sim3 is different (due to stochastic packet loss)
    # The seeds are different, so the loss pattern and delay jitter should vary
    # We should have some variation in completion times or timeline events
    assert sim1.completion_time != sim3.completion_time or sim1.pto_count != sim3.pto_count or sim1.total_srv_bytes_sent != sim3.total_srv_bytes_sent
