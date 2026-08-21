# -*- coding: utf-8 -*-
"""
testbed_netem.py
================
Loopback UDP micro-check for the flight packetization helper.

This is not QUIC and is not an external-network testbed. Loss is injected at
the application layer and ``rtt_ms`` is bookkeeping only.
"""

import socket
import time
import select
import random
import math

HEADER_BYTES = 60
DEFAULT_MTU = 1420

def run_socket_flight_test(server_flight_bytes: int, client_padding_bytes: int = 0, rtt_ms: float = 50.0, loss_rate: float = 0.0, deadline_ms: float = 300.0, seed: int = 42) -> dict:
    """
    Simulate real socket-based flight exchange between client socket and server socket over loopback.
    """
    rng = random.Random(seed)
    
    # 1. Setup UDP sockets
    srv_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    cli_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    
    srv_sock.bind(('127.0.0.1', 0))
    srv_port = srv_sock.getsockname()[1]
    
    cli_sock.bind(('127.0.0.1', 0))
    cli_port = cli_sock.getsockname()[1]
    
    srv_sock.setblocking(False)
    cli_sock.setblocking(False)

    start_time = time.time()
    
    # 2. Client sends Initial packet with padding
    client_payload_size = 1200 - HEADER_BYTES + client_padding_bytes
    client_datagram = b'I' * client_payload_size
    cli_sock.sendto(client_datagram, ('127.0.0.1', srv_port))
    client_wire_sent = len(client_datagram) + HEADER_BYTES

    # 3. Server receives Initial, computes anti-amplification credit (3x client wire)
    max_server_credit = 3 * client_wire_sent
    
    # Server packetization
    payload_per_pkt = DEFAULT_MTU - HEADER_BYTES
    num_packets = math.ceil(server_flight_bytes / payload_per_pkt)
    
    server_wire_sent = 0
    server_payload_received_by_client = 0
    
    # Send packets subject to credit limit and loss rate
    for p in range(num_packets):
        pkt_payload_size = min(payload_per_pkt, server_flight_bytes - p * payload_per_pkt)
        pkt_wire = pkt_payload_size + HEADER_BYTES
        
        if server_wire_sent + pkt_wire > max_server_credit:
            # Anti-amplification limit reached
            break
            
        pkt_data = b'S' * pkt_payload_size
        server_wire_sent += pkt_wire
        
        # Emulate loss
        if rng.random() >= loss_rate:
            srv_sock.sendto(pkt_data, ('127.0.0.1', cli_port))
            
            # Read on client side with delay emulation
            ready = select.select([cli_sock], [], [], 0.05)
            if ready[0]:
                data, _ = cli_sock.recvfrom(2048)
                server_payload_received_by_client += len(data)

    elapsed_ms = (time.time() - start_time) * 1000.0 + rtt_ms
    
    srv_sock.close()
    cli_sock.close()

    flight_complete = (server_payload_received_by_client >= server_flight_bytes)
    deadline_met = flight_complete and (elapsed_ms <= deadline_ms)

    return {
        "flight_complete": flight_complete,
        "deadline_met": deadline_met,
        "elapsed_ms": elapsed_ms,
        "server_wire_sent": server_wire_sent,
        "server_payload_received": server_payload_received_by_client,
        "client_wire_sent": client_wire_sent,
    }
