# -*- coding: utf-8 -*-
"""Integration and reproducibility checks for the repaired pipeline."""

import inspect
import math
import os
import re

import pandas as pd

from experiments.common import (
    DEADLINE_MS,
    REQUIRED_RESULT_FIELDS,
    get_config,
    precompute_cfb,
    run_one_simulation,
    write_baseline_hashes,
)
from traceflight.algorithms import estimate_cfb_record, get_adaptive_padding
from traceflight.algorithms import cfb_candidate_bytes
from traceflight.models import PROFILES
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


def test_handshake_profile_byte_sums():
    for profile in PROFILES.values():
        assert sum(r.size for r in profile.ranges) == profile.total_bytes


def test_server_packet_mtu_compliance():
    sim = Simulator(base_path(), profile_id="P2", seed=1)
    sim.adaptive_padding_bytes = get_adaptive_padding(PROFILES["P2"].total_bytes, sim.mtu)
    sim.run_simulation()
    for event in sim.handshake_timeline:
        if event["event"] == "tx":
            assert event["size"] <= sim.mtu
            if event["p_type"] in ("Initial", "Initial_Token"):
                assert event["size"] >= 1200


def test_retry_packet_mtu_and_sequence():
    sim = Simulator(base_path(), profile_id="P2", retry_mode=True, seed=1)
    result = sim.run_simulation()
    assert result["completed"] is True
    retry_tx = [e for e in sim.handshake_timeline if e["p_type"] == "Retry" and e["event"] == "tx"]
    retry_rx = [e for e in sim.handshake_timeline if e["p_type"] == "Retry" and e["event"] == "rx"]
    token_tx = [e for e in sim.handshake_timeline if e["p_type"] == "Initial_Token" and e["event"] == "tx"]
    assert retry_tx and retry_rx and token_tx
    assert retry_tx[0]["size"] <= sim.mtu
    assert all(1200 <= ev["size"] <= sim.mtu for ev in token_tx)
    assert retry_tx[0]["time"] < retry_rx[0]["time"] < token_tx[0]["time"]


def test_address_validation_release():
    sim = Simulator(base_path(), profile_id="P2", retry_mode=True, seed=1)
    sim.run_simulation()
    assert sim.address_validated is True
    assert sim.retry_done is True


def test_congestion_window_enforcement():
    sim = Simulator(base_path(), profile_id="P3", seed=1)
    sim.adaptive_padding_bytes = get_adaptive_padding(PROFILES["P3"].total_bytes, sim.mtu)
    sim.run_simulation()
    assert sim.cwnd_violations == 0
    assert sim.bytes_in_flight <= sim.cwnd + 10


def test_duplicate_wire_cap():
    sim = Simulator(base_path(loss_rate=0.05, jitter_ms=1.0), profile_id="P2", seed=2)
    sim.duplicate_mode = "ALL"
    sim.redundancy_cap = 0.25
    sim.run_simulation()
    flight_packets = -(-PROFILES["P2"].total_bytes // (sim.mtu - 60))
    flight_wire = PROFILES["P2"].total_bytes + 60 * flight_packets
    assert sim.duplicate_bytes_sent <= 0.25 * flight_wire


def test_queue_drop_is_accounted():
    sim = Simulator(base_path(queue_capacity_bytes=100), profile_id="P2", seed=1)
    result = sim.run_simulation()
    assert result["queue_drops"] > 0


def test_cfb_record_uses_deadline_semantics():
    rec = estimate_cfb_record(
        base_path(rtt_median_ms=400.0, rtt_p95_ms=420.0),
        PROFILES["P2"],
        deadline_ms=300.0,
        K_screen=3,
        K_final=4,
    )
    assert rec["cfb_feasible"] is False
    assert math.isnan(rec["cfb_bytes"]), "Infeasible CFB should return NaN for cfb_bytes"
    assert rec["wilson_lower_bound"] < 0.90


def test_cfb_returns_largest_feasible_candidate():
    rec = estimate_cfb_record(
        base_path(),
        PROFILES["P0"],
        reliability=0.50,
        deadline_ms=300.0,
        K_screen=3,
        K_final=4,
        candidates=[150, 350, 2100],
    )
    assert rec["cfb_feasible"] is True
    assert rec["cfb_bytes"] == PROFILES["P0"].total_bytes
    assert rec["wilson_lower_bound"] >= rec["reliability"]


def test_cfb_candidates_not_only_150_and_350():
    candidates = cfb_candidate_bytes(PROFILES["P2"], mtu=1200)
    assert len(set(candidates) - {150, 350}) > 3
    assert max(candidates) == PROFILES["P2"].total_bytes


def test_cfb_cache_feasible_and_infeasible_contract(tmp_path):
    df = pd.DataFrame([base_path()])
    cache_path = os.path.join(tmp_path, "cfb_cache.csv")
    cache = precompute_cfb(df, cache_path, reliability=0.70, K_screen=5, K_final=10, workers=1)
    rows = pd.read_csv(cache_path)
    assert {"cfb_feasible", "cfb_bytes", "wilson_lower_bound", "screening_trials", "confirmation_trials"}.issubset(rows.columns)
    for _, row in rows.iterrows():
        profile = PROFILES[row["profile_id"]]
        if bool(row["cfb_feasible"]):
            assert 150 <= row["cfb_bytes"] <= profile.total_bytes
            assert row["wilson_lower_bound"] >= row["reliability"]
        else:
            assert pd.isna(row["cfb_bytes"])
    assert len(cache) == len(PROFILES)


def test_cfb_does_not_truncate_a3_transport():
    row = run_one_simulation(
        base_path(),
        "P2",
        "A3",
        0,
        {
            "cfb_feasible": True,
            "cfb_bytes": 150,
            "predicted_probability": 1.0,
            "wilson_lower_bound": 1.0,
            "screening_trials": 3,
            "confirmation_trials": 4,
        },
        300000,
        DEADLINE_MS,
    )
    assert row["eventually_completed"] is True
    assert row["total_transmitted_wire_bytes"] > PROFILES["P2"].total_bytes
    assert row["cfb_bytes"] == 150


def test_no_receiver_state_oracle_in_recovery_scheduler():
    source = inspect.getsource(Simulator._select_recovery_segment)
    assert "server_ranges_received_by_client" not in source
    assert "received_intervals" not in source


def test_scheduler_recovery_choice_is_recorded():
    sim = Simulator(base_path(), profile_id="P2", seed=1)
    sim.active_scheduler = "TRACE-FLIGHT"
    from traceflight.models import Packet
    p1 = Packet("late", "server", 142, [("Finished", 0, 142)])
    p2 = Packet("early", "server", 150, [("ServerHello", 0, 150)])
    selected = sim._select_recovery_segment([p1, p2])
    assert selected[0] == "ServerHello"
    assert sim.recovery_choices[-1]["range_id"] == "ServerHello"


def test_baseline_config_hashes_are_unique(tmp_path):
    rows = write_baseline_hashes(os.path.join(tmp_path, "hashes.csv"))
    hashes = [row["config_hash"] for row in rows]
    assert len(hashes) == len(set(hashes))
    adaptive = next(row for row in rows if row["mechanism"] == "A1")
    assert "adaptive-three-times-budget" in adaptive["canonical_config"]
    assert "2434" not in adaptive["canonical_config"]
    b2 = next(row for row in rows if row["mechanism"] == "B2")
    b3 = next(row for row in rows if row["mechanism"] == "B3")
    assert "initial_flight_target_wire_bytes" in b2["canonical_config"]
    assert "2400" in b2["canonical_config"]
    assert "3600" in b3["canonical_config"]
    assert b2["config_hash"] != b3["config_hash"]


def test_result_schema_and_deadline_latency():
    row = run_one_simulation(base_path(), "P0", "B1", 0, None, 300000, DEADLINE_MS)
    assert list(row.keys()) == REQUIRED_RESULT_FIELDS
    if row["deadline_met"]:
        assert row["completion_time_ms"] <= row["deadline_ms"]


def test_plotting_code_has_no_simulator_or_manual_result_values():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    fig_script = os.path.join(root, "experiments", "generate_figures.py")
    content = open(fig_script, "r", encoding="utf-8").read()
    # No import or construction of the simulator; the word may be a diagram label.
    assert not re.search(r"from\s+traceflight\.transport|import\s+[^\n]*\bSimulator\b|\bSimulator\s*\(", content)
    assert "run_simulation" not in content
    assert "predicted_default_prob" not in content
    assert '["completed"]' not in content
    assert 'values="completed"' not in content
