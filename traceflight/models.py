# -*- coding: utf-8 -*-
"""
models.py
=========
Data models for TRACE-FLIGHT: ranges, handshake profiles, packets, events, and paths.
"""

class CRYPTORange:
    def __init__(self, range_id, size, dependencies=None):
        self.range_id = range_id
        self.size = size
        self.dependencies = dependencies if dependencies else []

    def __repr__(self):
        return f"CRYPTORange({self.range_id}, size={self.size}, deps={self.dependencies})"


class HandshakeProfile:
    def __init__(self, profile_id, name, total_bytes):
        self.profile_id = profile_id
        self.name = name
        self.total_bytes = total_bytes
        self.ranges = []

    def add_range(self, range_id, size, dependencies=None):
        self.ranges.append(CRYPTORange(range_id, size, dependencies))

    def __repr__(self):
        return f"HandshakeProfile({self.profile_id}, name={self.name}, total={self.total_bytes})"


def _make_p0():
    p = HandshakeProfile("P0", "Classical P-256", 2100)
    p.add_range("ServerHello", 150)
    p.add_range("ECDHEExchange", 64, ["ServerHello"])
    p.add_range("Certificates", 1500, ["ServerHello"])
    p.add_range("CertificateVerify", 256, ["ECDHEExchange", "Certificates"])
    p.add_range("Finished", 130, ["CertificateVerify"])
    return p

def _make_p1():
    p = HandshakeProfile("P1", "Hybrid P-256+ML-KEM-768", 8400)
    p.add_range("ServerHello", 150)
    p.add_range("HybridExchange", 1120, ["ServerHello"])
    p.add_range("Certificates", 4800, ["ServerHello"])
    p.add_range("CertificateVerify", 2188, ["HybridExchange", "Certificates"])
    p.add_range("Finished", 142, ["CertificateVerify"])
    return p

def _make_p2():
    p = HandshakeProfile("P2", "ML-KEM-768+ML-DSA-44", 10300)
    p.add_range("ServerHello", 150)
    p.add_range("KEMCiphertext", 1088, ["ServerHello"])
    p.add_range("Certificates", 6500, ["ServerHello"])
    p.add_range("CertificateVerify", 2420, ["KEMCiphertext", "Certificates"])
    p.add_range("Finished", 142, ["CertificateVerify"])
    return p

def _make_p3():
    p = HandshakeProfile("P3", "ML-KEM-1024+ML-DSA-65", 17200)
    p.add_range("ServerHello", 150)
    p.add_range("KEMCiphertext", 1568, ["ServerHello"])
    p.add_range("Certificates", 12000, ["ServerHello"])
    p.add_range("CertificateVerify", 3340, ["KEMCiphertext", "Certificates"])
    p.add_range("Finished", 142, ["CertificateVerify"])
    return p

PROFILES = {
    "P0": _make_p0(),
    "P1": _make_p1(),
    "P2": _make_p2(),
    "P3": _make_p3(),
}


class Packet:
    def __init__(self, packet_id, sender, payload_size, payload_ranges, p_type="Handshake", header_bytes=60):
        self.packet_id = packet_id
        self.sender = sender
        self.payload_size = payload_size
        self.payload_ranges = payload_ranges  # List of (range_id, start, end)
        self.p_type = p_type
        self.header_bytes = header_bytes
        self.wire_size = payload_size + header_bytes

    def __repr__(self):
        return f"Packet({self.packet_id}, sender={self.sender}, wire={self.wire_size}, type={self.p_type})"


class Event:
    def __init__(self, time, event_type, data):
        self.time = time
        self.event_type = event_type
        self.data = data

    def __lt__(self, other):
        return self.time < other.time

    def __repr__(self):
        return f"Event(time={self.time:.3f}, type={self.event_type})"
