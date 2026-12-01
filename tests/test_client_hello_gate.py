# -*- coding: utf-8 -*-
"""The ClientHello gate is on by default and is a no-op on a lossless path."""

from experiments.common import run_one_simulation

PATH = {
    "path_id": "gate_test", "rtt_median_ms": 40.0, "rtt_p95_ms": 44.0, "jitter_ms": 0.0,
    "loss_rate": 0.0, "loss_model": "independent", "burst_loss_gb": 0.0,
    "mtu_est_bytes": 1400, "bandwidth_mbps": 100.0, "queue_capacity_bytes": 102400,
}


def test_gate_default_on():
    from traceflight.transport import Simulator
    assert Simulator(PATH, profile_id="P2", seed=1).require_client_hello is True


def test_gate_noop_without_loss():
    for mech in ("B1", "B3", "A1"):
        a = run_one_simulation(PATH, "P2", mech, 0, None, 400000,
                               sim_options={"require_client_hello": False})
        b = run_one_simulation(PATH, "P2", mech, 0, None, 400000)
        assert a["completion_time_ms"] == b["completion_time_ms"]
        assert a["deadline_met"] == b["deadline_met"]


def test_realistic_client_hello_spans_two_datagrams():
    from traceflight.transport import Simulator
    sim = Simulator(PATH, profile_id="P2", seed=1)
    sim.client_hello_crypto_bytes = 1484  # 300 B + ML-KEM-768 key share
    assert sim._client_hello_datagrams() == 2
    assert sim._native_client_wire() == 2400
    row = run_one_simulation(PATH, "P2", "B1", 0, None, 400000,
                             sim_options={"client_hello_crypto_bytes": 1484})
    assert row["client_initial_datagrams"] == 2
    assert row["actual_client_initial_wire_bytes"] == 2400
    assert row["actual_padding_wire_bytes"] == 0
