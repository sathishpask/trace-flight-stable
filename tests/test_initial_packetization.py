# -*- coding: utf-8 -*-
"""QUIC Initial datagram packetization tests."""

import pytest

from experiments.common import canonical_config_hash, get_config, run_one_simulation
from traceflight.models import PROFILES
from traceflight.packetization import packetize_initial_flight
from traceflight.transport import Simulator


def base_path(**overrides):
    path = {
        "path_id": "unit_path",
        "rtt_median_ms": 40.0,
        "rtt_p95_ms": 44.0,
        "jitter_ms": 0.0,
        "loss_rate": 0.0,
        "loss_model": "independent",
        "burst_loss_gb": 0.0,
        "mtu_est_bytes": 1200,
        "bandwidth_mbps": 100.0,
        "queue_capacity_bytes": 102400,
    }
    path.update(overrides)
    return path


def test_initial_packetizer_mandatory_cases():
    assert packetize_initial_flight(1200, 1200) == [1200]
    assert packetize_initial_flight(1800, 1200) == [1200, 1200]
    assert packetize_initial_flight(2400, 1200) == [1200, 1200]
    assert packetize_initial_flight(3814, 1200) == [1200, 1200, 1200, 1200]

    sizes = packetize_initial_flight(3814, 1500)
    assert len(sizes) == 3
    assert sum(sizes) == 3814
    assert all(1200 <= size <= 1500 for size in sizes)

    sizes = packetize_initial_flight(1800, 1500)
    assert len(sizes) == 2
    assert sum(sizes) == 2400
    assert all(1200 <= size <= 1500 for size in sizes)


def test_initial_packetizer_rejects_too_small_mtu():
    with pytest.raises(ValueError):
        packetize_initial_flight(1200, 1199)


def test_initial_packetizer_minimum_valid_total():
    def feasible(total, mtu):
        for n_datagrams in range(1, 10):
            if n_datagrams * 1200 <= total <= n_datagrams * mtu:
                return True
        return False

    for required, mtu in [(1800, 1500), (3814, 1200), (5000, 1500)]:
        actual = sum(packetize_initial_flight(required, mtu))
        assert feasible(actual, mtu)
        for lower in range(required, actual):
            assert not feasible(lower, mtu)


def test_initial_timeline_events_respect_initial_size_bounds():
    sim = Simulator(base_path(), profile_id="P2", seed=42)
    sim.adaptive_padding_bytes = 2434
    sim.run_simulation()
    for event in sim.handshake_timeline:
        if event["event"] == "tx" and event["p_type"] == "Initial":
            assert 1200 <= event["size"] <= sim.mtu


def test_initial_token_timeline_events_respect_initial_size_bounds():
    sim = Simulator(base_path(), profile_id="P2", retry_mode=True, seed=42)
    sim.run_simulation()
    token_tx = [
        event for event in sim.handshake_timeline
        if event["event"] == "tx" and event["p_type"] == "Initial_Token"
    ]
    assert token_tx
    for event in token_tx:
        assert 1200 <= event["size"] <= sim.mtu


def test_b2_b3_actual_initial_flights_and_hashes_differ():
    path = base_path()
    b2 = run_one_simulation(path, "P2", "B2", 0, None, 300000)
    b3 = run_one_simulation(path, "P2", "B3", 0, None, 300000)
    assert b2["actual_client_initial_wire_bytes"] == 2400
    assert b3["actual_client_initial_wire_bytes"] == 3600
    assert b2["actual_client_initial_wire_bytes"] != b3["actual_client_initial_wire_bytes"]

    cfg_b2 = get_config("B2", PROFILES["P2"].total_bytes, 1200)
    cfg_b3 = get_config("B3", PROFILES["P2"].total_bytes, 1200)
    assert cfg_b2["initial_flight_target_wire_bytes"] == 2400
    assert cfg_b3["initial_flight_target_wire_bytes"] == 3600
    assert canonical_config_hash(cfg_b2) != canonical_config_hash(cfg_b3)
