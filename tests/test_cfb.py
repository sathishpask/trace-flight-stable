# -*- coding: utf-8 -*-
"""
test_cfb.py
===========
Tests that CFB values satisfy search boundary constraints (150 B <= CFB <= profile.total_bytes).
"""

from traceflight.models import PROFILES
from traceflight.algorithms import estimate_cfb

def test_cfb_bounds():
    path = {
        "rtt_median_ms": 40.0, "rtt_p95_ms": 44.0, "jitter_ms": 0.0,
        "loss_rate": 0.0, "mtu_est_bytes": 1200, "bandwidth_mbps": 100.0,
        "queue_capacity_bytes": 102400
    }
    
    profile = PROFILES["P2"]
    
    # Run CFB estimation on zero-loss path
    cfb, prob = estimate_cfb(
        path, profile, reliability=0.70, K_screen=5, K_final=10
    )
    
    # Check bounds
    assert 150 <= cfb <= profile.total_bytes
    assert cfb >= 150
    assert cfb <= 10300
