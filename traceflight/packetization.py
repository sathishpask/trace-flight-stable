# -*- coding: utf-8 -*-
"""QUIC Initial-flight packetization helpers."""

import math

MIN_INITIAL_DATAGRAM_WIRE_BYTES = 1200


def packetize_initial_flight(required_total_wire_bytes, mtu):
    """Return valid QUIC Initial datagram wire sizes for one client flight."""
    mtu = int(mtu)
    required_total_wire_bytes = int(math.ceil(required_total_wire_bytes))
    if mtu < MIN_INITIAL_DATAGRAM_WIRE_BYTES:
        raise ValueError("QUIC Initial packetization requires mtu >= 1200 bytes")
    if required_total_wire_bytes < 0:
        raise ValueError("required_total_wire_bytes must be non-negative")

    n_datagrams = max(1, math.ceil(required_total_wire_bytes / mtu))
    actual_total = max(
        required_total_wire_bytes,
        n_datagrams * MIN_INITIAL_DATAGRAM_WIRE_BYTES,
    )
    if actual_total > n_datagrams * mtu:
        raise ValueError("No valid Initial datagram split fits the path MTU")

    sizes = [MIN_INITIAL_DATAGRAM_WIRE_BYTES] * n_datagrams
    remaining = actual_total - MIN_INITIAL_DATAGRAM_WIRE_BYTES * n_datagrams
    for idx in range(n_datagrams):
        addition = min(remaining, mtu - MIN_INITIAL_DATAGRAM_WIRE_BYTES)
        sizes[idx] += addition
        remaining -= addition

    assert remaining == 0
    assert sum(sizes) == actual_total
    assert all(MIN_INITIAL_DATAGRAM_WIRE_BYTES <= size <= mtu for size in sizes)
    return sizes
