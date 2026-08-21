# -*- coding: utf-8 -*-
"""
test_padding.py
===============
Tests for adaptive padding calculation.
"""

from traceflight.algorithms import get_adaptive_padding, get_required_client_wire_bytes

def test_adaptive_padding_exact():
    # P2 Profile: 10,300 bytes of crypto
    # MTU: 1200, Header: 60 -> payload limit: 1140 B
    # server_packets = ceil(10300 / 1140) = 10
    # server_wire_bytes = 10300 + 10 * 60 = 10900 B
    # required_client_wire = ceil(10900 / 3) = 3634 B
    # padding_bytes = required_client_wire - 1200 = 2434 B
    pad = get_adaptive_padding(server_crypto_bytes=10300, mtu=1200)
    assert pad == 2434
    required = get_required_client_wire_bytes(server_crypto_bytes=10300, mtu=1200)
    assert required == 3634

    # Classical P0 Profile: 2,100 bytes of crypto
    # server_packets = ceil(2100 / 1140) = 2
    # server_wire_bytes = 2100 + 2 * 60 = 2220 B
    # required_client_wire = ceil(2220 / 3) = 740 B
    # required_client_wire (740) <= native_client_wire (1200) -> padding = 0 B
    pad_p0 = get_adaptive_padding(server_crypto_bytes=2100, mtu=1200)
    assert pad_p0 == 0

    # Ensure padding is capped by padding_cap
    pad_capped = get_adaptive_padding(server_crypto_bytes=10300, mtu=1200, padding_cap=1000)
    assert pad_capped == 1000

    # Test safety margin increases required padding
    pad_margin = get_adaptive_padding(server_crypto_bytes=10300, mtu=1200, safety_margin=300)
    # required_client_wire = ceil((10900 + 300) / 3) = 3734 B
    # padding_bytes = 3734 - 1200 = 2534 B
    assert pad_margin == 2534
