# -*- coding: utf-8 -*-
"""Transparent analytical approximations for modelled server-flight delivery.

These helpers are deliberately narrower than a QUIC performance model.  They
provide (i) the minimum *actual* valid Initial-flight wire budget under the
artifact's fixed-overhead packetization model and (ii) an IID-loss reference
curve.  The simulator, rather than this approximation, is the primary result.
"""

import math

from .packetization import packetize_initial_flight


def server_wire_budget(server_flight_bytes: int, mtu: int = 1420,
                       header_bytes: int = 60) -> int:
    """Wire bytes for one packetized server-flight transmission."""
    if server_flight_bytes < 0:
        raise ValueError("server_flight_bytes must be non-negative")
    if mtu <= header_bytes:
        raise ValueError("mtu must exceed header_bytes")
    packets = math.ceil(server_flight_bytes / (mtu - header_bytes))
    return server_flight_bytes + packets * header_bytes


def minimum_initial_flight(server_flight_bytes: int, mtu: int = 1420,
                           header_bytes: int = 60,
                           native_client_wire: int = 1200) -> tuple[int, list[int]]:
    """Return minimum actual client wire total and its valid datagram split.

    The result is conditional on knowing the server-flight size and MTU and on
    every datagram in the returned first flight reaching the server before it
    sends.  It removes only the anti-amplification byte-budget bottleneck.
    """
    required_credit_wire = math.ceil(
        server_wire_budget(server_flight_bytes, mtu, header_bytes) / 3
    )
    required_total = max(native_client_wire, required_credit_wire)
    datagrams = packetize_initial_flight(required_total, mtu)
    return sum(datagrams), datagrams


def calculate_optimal_padding(server_flight_bytes: int, mtu: int = 1420,
                              header_bytes: int = 60,
                              native_client_wire: int = 1200) -> int:
    """Minimum *actual transmitted* padding in the artifact packetizer."""
    actual_total, _ = minimum_initial_flight(
        server_flight_bytes, mtu, header_bytes, native_client_wire
    )
    return max(0, actual_total - native_client_wire)


def analytical_completion_probability(
    flight_bytes: int,
    mtu: int,
    rtt_ms: float,
    loss_rate: float,
    deadline_ms: float,
    client_padding: int = 0,
    initial_cwnd_pkts: int = 10,
    header_bytes: int = 60,
) -> float:
    """IID-loss reference probability, not a Markov or full-QUIC model.

    Each datagram has ``attempts`` independent delivery opportunities.  The
    nominal first transmission consumes enough RTT rounds for the congestion
    window and anti-amplification-limited first round; remaining whole RTTs
    provide recovery opportunities.  Queuing, ACK generation, loss detection,
    burst loss, and retransmission-window contention are intentionally absent.
    """
    if not 0.0 <= loss_rate <= 1.0:
        raise ValueError("loss_rate must be in [0, 1]")
    if rtt_ms <= 0 or deadline_ms < 0:
        raise ValueError("rtt_ms must be positive and deadline_ms non-negative")

    payload_per_pkt = mtu - header_bytes
    if payload_per_pkt <= 0:
        raise ValueError("mtu must exceed header_bytes")
    total_pkts = math.ceil(flight_bytes / payload_per_pkt)
    if total_pkts == 0:
        return 1.0

    client_wire = 1200 + max(0, client_padding)
    amp_credit = 3 * client_wire
    full_wire = payload_per_pkt + header_bytes
    first_round_cap = min(initial_cwnd_pkts, amp_credit // full_wire)
    if first_round_cap <= 0:
        return 0.0

    # A transparent capacity approximation: the first round may be amp-limited;
    # subsequent rounds can carry at most the initial CWND in this reference.
    remaining = max(0, total_pkts - first_round_cap)
    nominal_rounds = 1 + math.ceil(remaining / initial_cwnd_pkts)
    if nominal_rounds * rtt_ms > deadline_ms:
        return 0.0

    recovery_rounds = math.floor((deadline_ms - nominal_rounds * rtt_ms) / rtt_ms)
    attempts = 1 + recovery_rounds
    per_packet_delivery = 1.0 - loss_rate ** attempts
    return max(0.0, min(1.0, per_packet_delivery ** total_pkts))
