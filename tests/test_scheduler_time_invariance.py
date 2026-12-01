# -*- coding: utf-8 -*-
"""
test_scheduler_time_invariance.py
=================================
The CRYPTO-range and recovery scores must depend only on range-level state.
Connection-level quantities (deadline slack, RTT, PTO count, loss rate) are
shared by every candidate and therefore must not change the chosen order.
"""

import itertools

from traceflight.algorithms import recovery_score_segment, score_crypto_ranges
from traceflight.models import PROFILES

TIME_GRID = [0.0, 50.0, 199.0, 400.0, 1200.0]
RTT_GRID = [1.0, 20.0, 150.0, 600.0]


def test_crypto_range_order_independent_of_time_and_rtt():
    for profile in PROFILES.values():
        ranges = list(profile.ranges)
        for satisfied in (set(), {ranges[0].range_id}):
            reference = [
                r.range_id
                for r in score_crypto_ranges(ranges, profile, 0.0, 400.0, 40.0, satisfied)
            ]
            for t, rtt in itertools.product(TIME_GRID, RTT_GRID):
                order = [
                    r.range_id
                    for r in score_crypto_ranges(ranges, profile, t, 400.0, rtt, satisfied)
                ]
                assert order == reference


def test_recovery_score_independent_of_connection_state():
    profile = PROFILES["P2"]
    for r in profile.ranges:
        base = recovery_score_segment(r.range_id, profile, 0.0, 400.0, 40.0, 0, None, 0, 0.0)
        for t, rtt, pto, loss in itertools.product(TIME_GRID, RTT_GRID, (0, 3), (0.0, 0.05)):
            s = recovery_score_segment(r.range_id, profile, t, 400.0, rtt, 0, None, pto, loss)
            assert s == base
