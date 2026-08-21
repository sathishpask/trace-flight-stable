# -*- coding: utf-8 -*-
"""
test_theory_model.py
====================
Unit tests for the IID reference model and discrete padding optimization.
"""

import pytest
from traceflight.theory_model import (
    analytical_completion_probability,
    calculate_optimal_padding,
    minimum_initial_flight,
    server_wire_budget,
)

def test_calculate_optimal_padding():
    # 2100 bytes (P0): 2 packets of 1360 payload -> 2100 + 120 = 2220 wire. 2220/3 = 740 wire needed.
    # Native client wire is 1200 >= 740, so padding should be 0.
    pad_p0 = calculate_optimal_padding(2100, mtu=1420)
    assert pad_p0 == 0

    # 10300 bytes (P2): 8 packets of 1360 payload -> 10300 + 480 = 10780 wire. 10780/3 = 3594 wire needed.
    # Requested credit is 3594 bytes, but three valid Initial datagrams require
    # 3600 bytes in total.  The discrete optimum is therefore 2400 padding.
    pad_p2 = calculate_optimal_padding(10300, mtu=1420)
    assert pad_p2 == 2400

    actual, datagrams = minimum_initial_flight(10300, mtu=1420)
    assert actual == 3600
    assert datagrams == [1200, 1200, 1200]
    assert 3 * actual >= server_wire_budget(10300, mtu=1420)


def test_discrete_padding_is_minimal():
    actual, datagrams = minimum_initial_flight(17200, mtu=1420)
    assert all(1200 <= value <= 1420 for value in datagrams)
    assert 3 * actual >= server_wire_budget(17200, mtu=1420)
    # One fewer wire byte either violates the required credit or cannot be
    # represented with the minimum number of valid Initial datagrams.
    required = (server_wire_budget(17200, mtu=1420) + 2) // 3
    assert actual == max(required, 1200 * len(datagrams))

def test_analytical_completion_probability():
    # Zero loss, sufficient time -> prob 1.0
    prob = analytical_completion_probability(flight_bytes=2100, mtu=1420, rtt_ms=50.0, loss_rate=0.0, deadline_ms=300.0)
    assert prob == 1.0

    # Zero loss, deadline < 1 RTT -> prob 0.0
    prob_fast = analytical_completion_probability(flight_bytes=2100, mtu=1420, rtt_ms=50.0, loss_rate=0.0, deadline_ms=20.0)
    assert prob_fast == 0.0

    # Multiple whole-RTT recovery opportunities make the IID reference high.
    prob_loss = analytical_completion_probability(flight_bytes=8400, mtu=1420, rtt_ms=40.0, loss_rate=0.05, deadline_ms=300.0, client_padding=2500)
    assert 0.85 <= prob_loss <= 1.0

    # More deadline slack cannot reduce the IID reference probability.
    short = analytical_completion_probability(8400, 1420, 40.0, 0.05, 120.0, 2500)
    long = analytical_completion_probability(8400, 1420, 40.0, 0.05, 300.0, 2500)
    assert short <= long
