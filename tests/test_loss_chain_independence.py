"""Client and server directions have independent burst-loss chains.

Extra client datagrams must not change the loss pattern seen by the server
flight (the submitted version shared one Gilbert-Elliott chain and RNG).
"""
from traceflight.transport import Simulator

PATH = {
    "path_id": "ge", "rtt_median_ms": 100.0, "rtt_p95_ms": 110.0, "jitter_ms": 1.0,
    "loss_rate": 0.02, "loss_model": "gilbert_elliott", "burst_loss_gb": 0.35,
    "mtu_est_bytes": 1500, "bandwidth_mbps": 50.0, "queue_capacity_bytes": 100000,
}


def _s2c_draws(n_client_draws, seed=11, k=200):
    sim = Simulator(PATH, profile_id="P2", seed=seed)
    for _ in range(n_client_draws):
        sim._packet_lost("c2s")
    return [sim._packet_lost("s2c") for _ in range(k)]


def test_server_losses_do_not_depend_on_client_datagram_count():
    base = _s2c_draws(0)
    assert _s2c_draws(1) == base
    assert _s2c_draws(5) == base


def test_chains_start_from_stationary_distribution():
    starts = [Simulator(PATH, profile_id="P2", seed=s)._ge["s2c"] for s in range(4000)]
    p_bad = 0.02 / (0.02 + 0.40)
    assert abs(sum(starts) / len(starts) - p_bad) < 0.015


def test_handshake_datagrams_are_1200_bytes_by_default():
    sim = Simulator(PATH, profile_id="P2", seed=1)
    assert sim.mtu == 1200 and sim.path_mtu == 1500
    assert sim.cwnd == 12000
    legacy = Simulator(dict(PATH, handshake_datagram_bytes=0), profile_id="P2", seed=1)
    assert legacy.mtu == 1500 and legacy.cwnd == 14720
