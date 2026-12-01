# -*- coding: utf-8 -*-
"""
algorithms.py
=============
Interval math, sender-visible scheduling, selective redundancy, CFB estimation,
and adaptive padding.
"""

import math

DEFAULT_CFB_SCREENING_TRIALS = 100
HANDSHAKE_DATAGRAM_BYTES = 1200


def handshake_datagram_bytes(path_row):
    """Datagram size used during the handshake.

    QUIC endpoints send 1,200-byte datagrams until path-MTU discovery has
    completed (RFC 9000, 14), which does not happen before the handshake
    ends, so the handshake datagram is min(path MTU, 1200) and the initial
    congestion window is min(10 x 1200, max(2 x 1200, 14720)) = 12,000 bytes
    (RFC 9002, 7.2).  A path row may set ``handshake_datagram_bytes`` to 0 to
    use the full path MTU instead (the submitted version's model).
    """
    mtu = int(path_row["mtu_est_bytes"])
    cap = path_row.get("handshake_datagram_bytes", HANDSHAKE_DATAGRAM_BYTES)
    if cap is None or cap != cap or int(cap) <= 0:
        return mtu
    return min(mtu, int(cap))
DEFAULT_CFB_CONFIRMATION_TRIALS = 500


def merge_intervals(intervals):
    """Merge overlapping or adjacent intervals."""
    if not intervals:
        return []
    ordered = sorted(intervals, key=lambda x: x[0])
    merged = [ordered[0]]
    for cur in ordered[1:]:
        prev = merged[-1]
        if cur[0] <= prev[1]:
            merged[-1] = (prev[0], max(prev[1], cur[1]))
        else:
            merged.append(cur)
    return merged


def subtract_intervals(base, sub):
    """Subtract sub intervals from base intervals."""
    result = []
    for b0, b1 in merge_intervals(base):
        gaps = [(b0, b1)]
        for s0, s1 in merge_intervals(sub):
            next_gaps = []
            for g0, g1 in gaps:
                if s1 <= g0 or s0 >= g1:
                    next_gaps.append((g0, g1))
                else:
                    if s0 > g0:
                        next_gaps.append((g0, s0))
                    if s1 < g1:
                        next_gaps.append((s1, g1))
            gaps = next_gaps
        result.extend(gaps)
    return merge_intervals(result)


def is_range_complete(intervals, target_size):
    """Check whether intervals cover [0, target_size]."""
    if target_size <= 0:
        return True
    merged = merge_intervals(intervals)
    return bool(merged) and merged[0][0] == 0 and merged[0][1] >= target_size


def wilson_lower_bound(successes: int, n: int, confidence: float = 0.95) -> float:
    """Return a one-sided Wilson lower confidence bound."""
    if n == 0:
        return 0.0
    if abs(confidence - 0.95) < 1e-4:
        z = 1.6448536269514722
    elif abs(confidence - 0.90) < 1e-4:
        z = 1.2815515655446004
    else:
        z = 1.6448536269514722
    phat = successes / n
    denom = 1.0 + z * z / n
    center = phat + z * z / (2 * n)
    spread = z * math.sqrt(max(0.0, phat * (1.0 - phat) / n + z * z / (4 * n * n)))
    return (center - spread) / denom


CRITICAL_RANGE_IDS = {
    "ServerHello",
    "KEMCiphertext",
    "HybridExchange",
    "CertificateVerify",
    "Finished",
}


def build_dep_gain_map(profile):
    """Compute a simple direct-dependency gain for each range."""
    gain = {}
    range_ids = [r.range_id for r in profile.ranges]
    for target in range_ids:
        count = 0
        for r in profile.ranges:
            if target in r.dependencies:
                count += 1
        gain[target] = count + 1
    return gain


def deps_satisfied(range_obj, satisfied_set):
    """Return true if all dependencies of range_obj are sender-visible satisfied."""
    return all(d in satisfied_set for d in range_obj.dependencies)


def score_crypto_ranges(sendable_ranges, profile, current_time, deadline, rtt, satisfied_set=None):
    """
    Reorder sendable ranges by a sender-visible dependency-aware score.

        pi(r) = G_r * Psi_r / (size_r + 1)

    All candidate ranges share one deadline, so a deadline-slack factor such
    as exp(-0.5 (D - t) / RTT) is identical for every candidate at a given
    scheduling instant and cannot change the ordering.  Earlier versions
    multiplied the score by that factor; it has been removed because it was
    order-irrelevant.  ``current_time``, ``deadline`` and ``rtt`` are kept in
    the signature for API compatibility and are intentionally unused.

    The satisfied set is supplied by the sender and must not include
    receiver-ground-truth intervals.
    """
    del current_time, deadline, rtt  # order-irrelevant; see docstring
    if satisfied_set is None:
        satisfied_set = set()
    dep_gain = build_dep_gain_map(profile)
    scored = []
    for r in sendable_ranges:
        readiness = 1.0 if deps_satisfied(r, satisfied_set) else 0.3
        score = dep_gain.get(r.range_id, 1) * readiness / (r.size + 1)
        scored.append((score, r))
    scored.sort(reverse=True, key=lambda x: x[0])
    return [r for _, r in scored]


def recovery_score_segment(range_id, profile, current_time, deadline, rtt,
                           segment_start=0, segment_end=None, pto_count=0,
                           loss_rate=0.0):
    """Score a missing segment for PTO recovery using sender-visible state.

        rho(s) = (G_r + 1 / (1 + offset_s)) / (len_s + H)

    Deadline slack, PTO count and path loss rate are connection-level
    quantities shared by every candidate segment in one selection, so a
    multiplicative factor built from them cannot change which segment is
    chosen.  That factor has been removed; the corresponding arguments are
    kept for API compatibility and are intentionally unused.
    """
    del current_time, deadline, rtt, pto_count, loss_rate  # order-irrelevant
    dep_gain = build_dep_gain_map(profile).get(range_id, 1)
    range_obj = next((r for r in profile.ranges if r.range_id == range_id), None)
    range_size = range_obj.size if range_obj else 1
    segment_end = range_size if segment_end is None else segment_end
    wire_cost = max(segment_end - segment_start, 1) + 60
    prefix_bonus = 1.0 / (1.0 + max(segment_start, 0))
    return (dep_gain + prefix_bonus) / wire_cost


def should_duplicate_packet(packet_wire_size, packet_segments, duplicate_wire_bytes,
                            flight_wire_bytes, redundancy_cap, loss_rate,
                            deadline_slack_ms=None, estimated_pto_ms=None,
                            loss_model="independent", burst_loss_gb=0.0):
    """Decide whether a packet should be duplicated under the configured cap."""
    budget = redundancy_cap * flight_wire_bytes
    if duplicate_wire_bytes + packet_wire_size > budget:
        return False
    effective_loss = loss_rate
    if loss_model == "gilbert_elliott":
        effective_loss = max(loss_rate, burst_loss_gb)
    if effective_loss < 0.01:
        return False
    if deadline_slack_ms is not None and estimated_pto_ms is not None:
        if deadline_slack_ms > 2.0 * estimated_pto_ms and effective_loss < 0.05:
            return False
    return any(r_id in CRITICAL_RANGE_IDS for r_id, _, _ in packet_segments)


def get_required_client_wire_bytes(server_crypto_bytes: int, mtu: int,
                                   safety_margin: int = 0,
                                   native_client_wire_bytes: int = 1200,
                                   header_bytes: int = 60) -> int:
    """Calculate the client wire budget required by the three-times rule."""
    payload_per_packet = mtu - header_bytes
    if payload_per_packet <= 0:
        raise ValueError("mtu must exceed header_bytes")
    server_packets = math.ceil(server_crypto_bytes / payload_per_packet)
    server_wire_bytes = server_crypto_bytes + server_packets * header_bytes
    required_client_wire = math.ceil((server_wire_bytes + safety_margin) / 3)
    return max(native_client_wire_bytes, required_client_wire)


def get_adaptive_padding(server_crypto_bytes: int, mtu: int, safety_margin: int = 0,
                         padding_cap: int = 20000, native_client_wire_bytes: int = 1200,
                         header_bytes: int = 60) -> int:
    """Calculate requested adaptive padding wire bytes from the frozen specification."""
    required_client_wire = get_required_client_wire_bytes(
        server_crypto_bytes,
        mtu,
        safety_margin=safety_margin,
        native_client_wire_bytes=native_client_wire_bytes,
        header_bytes=header_bytes,
    )
    return min(padding_cap, max(0, required_client_wire - native_client_wire_bytes))


def cfb_candidate_bytes(profile, mtu=None, header_bytes=60):
    """Return CFB candidates from largest to smallest on meaningful byte boundaries."""
    total = profile.total_bytes
    values = {150, total}
    if mtu is not None:
        payload = max(1, int(mtu) - header_bytes)
        for n in range(1, math.ceil(total / payload) + 1):
            values.add(min(total, n * payload))
    cumulative = 0
    for range_obj in profile.ranges:
        cumulative += range_obj.size
        values.add(min(total, max(150, cumulative)))
    step = max(250, total // 20)
    for value in range(150, total + 1, step):
        values.add(value)
    return sorted((v for v in values if 150 <= v <= total), reverse=True)


def _run_cfb_trials(path_row, profile, flight_bytes, deadline, padding, seeds):
    from traceflight.transport import Simulator
    from traceflight.metrics import evaluate_metrics

    successes = 0
    for seed in seeds:
        sim = Simulator(
            path_row,
            profile.profile_id,
            deadline=deadline,
            max_server_flight_bytes=flight_bytes,
            seed=seed,
        )
        sim.adaptive_padding_bytes = padding
        result = sim.run_simulation()
        if evaluate_metrics(result, deadline_ms=deadline)["deadline_met"]:
            successes += 1
    n = len(seeds)
    return {
        "candidate": flight_bytes,
        "successes": successes,
        "trials": n,
        "predicted_probability": successes / n if n else 0.0,
        "wilson_lower_bound": wilson_lower_bound(successes, n, confidence=0.95),
    }


def estimate_cfb_record(path_row, profile, reliability=0.90, deadline_ms=None,
                        K_screen=DEFAULT_CFB_SCREENING_TRIALS,
                        K_final=DEFAULT_CFB_CONFIRMATION_TRIALS,
                        seed_base_screen=100000, seed_base_confirm=200000,
                        cfb_mechanism="adaptive-three-times-budget",
                        candidates=None):
    """
    Estimate the largest CFB satisfying deadline success at the requested
    reliability. Nested simulations use disjoint seed spaces and private RNGs.
    """
    profile_total = profile.total_bytes
    deadline = deadline_ms if deadline_ms is not None else path_row.get("deadline_ms", 300.0)
    mtu = handshake_datagram_bytes(path_row)
    pad = get_adaptive_padding(profile_total, mtu)
    search = sorted(candidates or cfb_candidate_bytes(profile, mtu), reverse=True)
    screen_seeds = [seed_base_screen + k for k in range(K_screen)]
    confirm_seeds = [seed_base_confirm + k for k in range(K_final)]

    screening_results = []
    confirmation_results = {}
    best_screen = None

    for candidate in search:
        screen = _run_cfb_trials(path_row, profile, candidate, deadline, pad, screen_seeds)
        screening_results.append(screen)
        if best_screen is None or screen["wilson_lower_bound"] > best_screen["wilson_lower_bound"]:
            best_screen = screen
        if screen["wilson_lower_bound"] < reliability:
            continue
        confirm = _run_cfb_trials(path_row, profile, candidate, deadline, pad, confirm_seeds)
        confirmation_results[candidate] = confirm
        if confirm["wilson_lower_bound"] >= reliability:
            return {
                "cfb_feasible": True,
                "cfb_bytes": int(candidate),
                "predicted_probability": float(confirm["predicted_probability"]),
                "wilson_lower_bound": float(confirm["wilson_lower_bound"]),
                "screening_trials": int(K_screen),
                "confirmation_trials": int(K_final),
                "deadline_ms": float(deadline),
                "reliability": float(reliability),
                "mechanism": cfb_mechanism,
            }

    fallback_candidate = best_screen["candidate"] if best_screen is not None else search[-1]
    confirm = confirmation_results.get(fallback_candidate)
    if confirm is None:
        confirm = _run_cfb_trials(path_row, profile, fallback_candidate, deadline, pad, confirm_seeds)
    if confirm["wilson_lower_bound"] >= reliability:
        return {
            "cfb_feasible": True,
            "cfb_bytes": int(fallback_candidate),
            "predicted_probability": float(confirm["predicted_probability"]),
            "wilson_lower_bound": float(confirm["wilson_lower_bound"]),
            "screening_trials": int(K_screen),
            "confirmation_trials": int(K_final),
            "deadline_ms": float(deadline),
            "reliability": float(reliability),
            "mechanism": cfb_mechanism,
        }

    return {
        "cfb_feasible": False,
        "cfb_bytes": math.nan,
        "predicted_probability": float(confirm["predicted_probability"]),
        "wilson_lower_bound": float(confirm["wilson_lower_bound"]),
        "screening_trials": int(K_screen),
        "confirmation_trials": int(K_final),
        "deadline_ms": float(deadline),
        "reliability": float(reliability),
        "mechanism": cfb_mechanism,
    }


def estimate_cfb(path_row, profile, reliability=0.90,
                 K_screen=DEFAULT_CFB_SCREENING_TRIALS,
                 K_final=DEFAULT_CFB_CONFIRMATION_TRIALS,
                 seed_base_screen=100000, seed_base_confirm=200000):
    """Backward-compatible tuple wrapper around estimate_cfb_record."""
    rec = estimate_cfb_record(
        path_row,
        profile,
        reliability=reliability,
        K_screen=K_screen,
        K_final=K_final,
        seed_base_screen=seed_base_screen,
        seed_base_confirm=seed_base_confirm,
    )
    return rec["cfb_bytes"], rec["predicted_probability"]
