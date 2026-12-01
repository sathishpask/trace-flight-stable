# -*- coding: utf-8 -*-
"""
transport.py
============
Coordinate event loop, QUIC states, anti-amplification validation, PTO timing, Retry mode, and timelines.
"""

import math
import heapq
import random

from traceflight.models import Packet, Event, PROFILES
from traceflight.link import get_serialization_delay, simulate_packet_loss
from traceflight.algorithms import (
    merge_intervals, subtract_intervals, is_range_complete,
    score_crypto_ranges, recovery_score_segment, should_duplicate_packet,
    handshake_datagram_bytes,
)
from traceflight.packetization import (
    MIN_INITIAL_DATAGRAM_WIRE_BYTES,
    packetize_initial_flight,
)

HEADER_BYTES = 60
NATIVE_CLIENT_INITIAL_WIRE_BYTES = MIN_INITIAL_DATAGRAM_WIRE_BYTES

class Simulator:
    def __init__(self, path_row, profile_id="P2", deadline=300.0,
                 reliability=0.90, seed=42, max_server_flight_bytes=None,
                 retry_mode=False):
        # Path parameters
        self.path_id          = path_row.get("path_id", "unknown_path")
        self.rtt              = path_row["rtt_median_ms"]
        self.rtt_p95          = path_row["rtt_p95_ms"]
        self.jitter           = path_row["jitter_ms"]
        self.loss_rate        = path_row["loss_rate"]
        self.path_mtu         = path_row["mtu_est_bytes"]
        self.mtu              = handshake_datagram_bytes(path_row)
        self.loss_model       = path_row.get("loss_model", "independent")
        self.burst_loss_gb    = path_row.get("burst_loss_gb", 0.0)
        self.bandwidth_mbps   = path_row.get("bandwidth_mbps", 10.0)
        self.queue_capacity   = path_row.get("queue_capacity_bytes", 50000)

        self.max_server_flight_bytes = max_server_flight_bytes
        self.profile_id   = profile_id
        self.profile      = PROFILES[profile_id]
        self.deadline     = deadline
        self.reliability  = reliability
        self.seed         = seed
        self.retry_mode   = retry_mode

        # Event queue
        self.events       = []
        self.current_time = 0.0

        # Private RNG
        # keyed by path and seed: no random draws are shared across paths
        self.rng = random.Random(f"{self.path_id}-{self.seed}")

        # Anti-amplification
        self.client_bytes_received_by_server = 0.0
        self.server_bytes_sent               = 0.0
        self.server_bytes_received_by_client = 0.0
        self.address_validated               = False

        # Retry state
        self.retry_done   = False   # True once token Initial received
        self.retry_sent   = False
        self.retry_received = False
        self.retry_timeout_time = None

        # Link serialisation
        self.next_link_srv  = 0.0
        self.next_link_cli  = 0.0
        self.queue_srv      = 0       # bytes currently in server link queue
        self.queue_cli      = 0

        # Congestion control
        self.cwnd           = min(10 * self.mtu, max(2 * self.mtu, 14720))
        self.bytes_in_flight = 0.0

        # Handshake interval tracking
        self.server_ranges_acked            = {}
        self.server_ranges_in_flight        = {}
        self.server_ranges_received_by_client = {}

        # Packet tracking
        self.unacked_packets  = {}          # packet_id -> Packet
        self.packet_tx_times  = {}          # packet_id -> time
        self.packet_counter   = 0
        self.pto_count        = 0
        self.pto_scheduled_time = None
        self.completed        = False
        self.completion_time  = None
        self.handshake_timeline = []

        # Delayed-ACK state
        self.acks_pending_count = 0
        self.ack_timer_time     = None
        self.pending_ack_ranges = []

        # Statistics
        self.total_srv_bytes_sent  = 0.0
        self.total_cli_bytes_sent  = 0.0
        self.retransmitted_payload_bytes = 0.0
        self.retransmitted_wire_bytes = 0.0
        self.duplicate_payload_bytes = 0.0
        self.duplicate_bytes_sent  = 0.0
        self.padding_payload_bytes = 0.0
        self.padding_wire_bytes = 0.0
        self.requested_padding_wire_bytes = 0.0
        self.actual_padding_wire_bytes = 0.0
        self.required_client_wire_bytes = float(NATIVE_CLIENT_INITIAL_WIRE_BYTES)
        self.actual_client_initial_wire_bytes = 0.0
        self.client_initial_wire_bytes = 0.0
        self.original_server_datagrams = 0
        self.retransmission_datagrams = 0
        self.duplicate_datagrams = 0
        self.client_initial_datagrams = 0
        self.initial_datagram_min_size_violations = 0
        self.initial_datagram_mtu_violations = 0
        self.ack_datagrams = 0
        self.retry_datagrams = 0
        self.amp_blocked_time      = 0.0
        self._amp_block_start      = None
        self.amp_violations        = 0
        self.cwnd_violations       = 0
        self.max_amp_ratio         = 0.0
        self.queue_drops           = 0

        # Track whether all mandatory bytes have been sent at least once
        self._all_mandatory_sent   = False

        # Scheduler & redundancy parameters
        self.active_scheduler      = "EOF"
        self.adaptive_padding_bytes = 0
        self.initial_flight_target_wire_bytes = None
        self._primary_initial_flight_recorded = False
        self.selective_redundancy_active = False
        self.duplicate_mode        = "SELECTIVE"   # "ALL" or "SELECTIVE"
        self.redundancy_cap        = 0.25
        self.recovery_choices      = []

        # The server acts on a client Initial flight only after the datagram
        # carrying the ClientHello arrives.  Padding-only datagrams still
        # count toward anti-amplification credit (RFC 9000, 8.1) but cannot
        # substitute for a lost ClientHello.  Set False to reproduce the
        # submitted (v1) semantics, in which any client datagram triggered
        # the server flight.
        self.require_client_hello  = True
        self._client_hello_seen    = {}
        # Optional ClientHello CRYPTO size in bytes.  None keeps the submitted
        # model (ClientHello fits one 1,200-byte Initial).  When set, the
        # native client flight spans ceil(CH / (MTU - header)) datagrams, each
        # padded to the 1,200-byte minimum, and the server needs all of them.
        self.client_hello_crypto_bytes = None

        # Gilbert-Elliott state, one independent chain per direction.
        # Each direction has its own loss RNG and starts from the chain's
        # stationary distribution.  (The submitted version used one chain for
        # both directions, starting in the good state and sharing the main
        # RNG, so every extra client datagram moved the chain towards a loss
        # burst just before the server flight.  Set ``shared_loss_chain`` to
        # True to reproduce that model.)  The loss RNGs are keyed by path and
        # seed, so loss realizations are independent across paths; with the
        # shared RNG, seed index k drew the same loss sequence on all paths.
        self.p_good_to_bad   = 0.02
        self.p_bad_to_good   = 0.40
        self.shared_loss_chain = False
        self._loss_rng = {
            "c2s": random.Random(f"{self.path_id}-{self.seed}-loss-c2s"),
            "s2c": random.Random(f"{self.path_id}-{self.seed}-loss-s2c"),
        }
        p_bad = self.p_good_to_bad / (self.p_good_to_bad + self.p_bad_to_good)
        self._ge = {d: int(r.random() < p_bad) for d, r in self._loss_rng.items()}
        self.ge_state        = 0   # shared chain (legacy model only)

    def _packet_lost(self, direction):
        """Loss draw for one datagram; ``direction`` is 'c2s' or 's2c'."""
        if self.shared_loss_chain:
            lost, self.ge_state = simulate_packet_loss(
                self.loss_rate, self.loss_model, self.ge_state,
                self.p_good_to_bad, self.p_bad_to_good, self.burst_loss_gb, self.rng)
            return lost
        lost, self._ge[direction] = simulate_packet_loss(
            self.loss_rate, self.loss_model, self._ge[direction],
            self.p_good_to_bad, self.p_bad_to_good, self.burst_loss_gb,
            self._loss_rng[direction])
        return lost

    def _add(self, time, etype, data):
        heapq.heappush(self.events, Event(time, etype, data))

    def _prop_delay(self):
        d = (self.rtt / 2.0) + self.rng.gauss(0, self.jitter / 2.0)
        return max(0.1, d)

    def trigger_handshake_finished(self):
        self.completed       = True
        self.completion_time = self.current_time

    def _range_size_capped(self, range_id):
        size = next(r.size for r in self.profile.ranges if r.range_id == range_id)
        if self.max_server_flight_bytes is not None:
            offset = 0
            for r in self.profile.ranges:
                if r.range_id == range_id:
                    break
                offset += r.size
            if offset >= self.max_server_flight_bytes:
                return 0
            size = min(size, self.max_server_flight_bytes - offset)
        return size

    def _is_acked(self, range_id):
        size = self._range_size_capped(range_id)
        if size == 0:
            return True
        return is_range_complete(self.server_ranges_acked.get(range_id, []), size)

    def _is_received(self, range_id):
        size = self._range_size_capped(range_id)
        if size == 0:
            return True
        return is_range_complete(self.server_ranges_received_by_client.get(range_id, []), size)

    def _sendable_ranges(self):
        result, cum = [], 0
        for r in self.profile.ranges:
            if self.max_server_flight_bytes is not None and cum >= self.max_server_flight_bytes:
                break
            if not self._is_acked(r.range_id):
                result.append(r)
            cum += r.size
        return result

    def _check_all_mandatory_sent(self):
        for r in self._sendable_ranges():
            sz = self._range_size_capped(r.range_id)
            acked = self.server_ranges_acked.get(r.range_id, [])
            inflight = self.server_ranges_in_flight.get(r.range_id, [])
            covered = merge_intervals(acked + inflight)
            unsent = subtract_intervals([(0, sz)], covered)
            if unsent:
                return False
        return True

    def _amp_credit(self):
        if self.address_validated:
            return 1e9
        if self.client_bytes_received_by_server <= 0:
            return 0.0
        return 3.0 * self.client_bytes_received_by_server - self.server_bytes_sent

    def _payload_credit(self):
        amp   = self._amp_credit()
        cwnd  = self.cwnd - self.bytes_in_flight
        wire  = min(amp, cwnd)
        return max(0.0, wire - HEADER_BYTES)

    def _check_invariants(self, wire_size):
        if not self.address_validated and self.client_bytes_received_by_server > 0:
            ratio = self.server_bytes_sent / self.client_bytes_received_by_server
            if ratio > self.max_amp_ratio:
                self.max_amp_ratio = ratio
            if ratio > 3.0001:
                self.amp_violations += 1
        if self.bytes_in_flight > self.cwnd + 10:
            self.cwnd_violations += 1

    def _transmit_server_packet(self, packet, purpose="original", track_recovery=True):
        if packet.wire_size > self.mtu:
            raise ValueError(f"Datagram wire_size {packet.wire_size} exceeds path MTU {self.mtu}")

        if self.queue_srv + packet.wire_size > self.queue_capacity:
            self.queue_drops += 1
            self._schedule_pto(override_time=self.current_time + 1.0)
            return False

        self.queue_srv += packet.wire_size
        ser = get_serialization_delay(packet.wire_size, self.bandwidth_mbps)
        tx_start = max(self.current_time, self.next_link_srv)
        tx_end   = tx_start + ser
        self.next_link_srv = tx_end

        self._add(tx_end, "SRV_Q_POP", packet.wire_size)

        self.server_bytes_sent     += packet.wire_size
        self.total_srv_bytes_sent  += packet.wire_size

        if purpose == "retransmission":
            self.retransmission_datagrams += 1
            self.retransmitted_payload_bytes += packet.payload_size
            self.retransmitted_wire_bytes += packet.wire_size
        elif purpose == "duplicate":
            self.duplicate_datagrams += 1
            self.duplicate_payload_bytes += packet.payload_size
            self.duplicate_bytes_sent += packet.wire_size
        elif purpose == "retry":
            self.retry_datagrams += 1
        else:
            self.original_server_datagrams += 1

        if track_recovery:
            self.bytes_in_flight       += packet.wire_size
            self.unacked_packets[packet.packet_id] = packet
            self.packet_tx_times[packet.packet_id] = tx_end

            for r_id, r_start, r_end in packet.payload_ranges:
                self.server_ranges_in_flight.setdefault(r_id, []).append((r_start, r_end))

        self._check_invariants(packet.wire_size)
        if track_recovery:
            self._update_pto_timer()

        self.handshake_timeline.append({
            "time": tx_start, "event": "tx", "sender": "server",
            "packet_id": packet.packet_id, "p_type": packet.p_type,
            "size": packet.wire_size, "purpose": purpose,
        })

        arrival = tx_end + self._prop_delay()
        is_lost = self._packet_lost("s2c")
        if not is_lost:
            self._add(arrival, "RX_PACKET", packet)
        return True

    def _transmit_client_packet(self, packet):
        if packet.p_type in ("Initial", "Initial_Token"):
            if packet.wire_size < MIN_INITIAL_DATAGRAM_WIRE_BYTES:
                self.initial_datagram_min_size_violations += 1
            if packet.wire_size > self.mtu:
                self.initial_datagram_mtu_violations += 1
        if packet.wire_size > self.mtu:
            raise ValueError(f"Datagram wire_size {packet.wire_size} exceeds path MTU {self.mtu}")

        if self.queue_cli + packet.wire_size > self.queue_capacity:
            self.queue_drops += 1
            return False

        self.queue_cli += packet.wire_size
        self.total_cli_bytes_sent += packet.wire_size
        ser     = get_serialization_delay(packet.wire_size, self.bandwidth_mbps)
        tx_start = max(self.current_time, self.next_link_cli)
        tx_end   = tx_start + ser
        self.next_link_cli = tx_end

        self._add(tx_end, "CLI_Q_POP", packet.wire_size)

        self.handshake_timeline.append({
            "time": tx_start, "event": "tx", "sender": "client",
            "packet_id": packet.packet_id, "p_type": packet.p_type,
            "size": packet.wire_size,
        })

        if packet.p_type in ("Initial", "Initial_Token"):
            self.client_initial_datagrams += 1
            self.client_initial_wire_bytes += packet.wire_size
        elif packet.p_type == "ACK":
            self.ack_datagrams += 1

        arrival = tx_end + self._prop_delay()
        is_lost = self._packet_lost("c2s")
        if not is_lost:
            self._add(arrival, "RX_PACKET", packet)
        return True


    def _update_pto_timer(self):
        base = max(self.rtt * 1.5 + 4 * self.jitter, 100.0)
        rto  = base * (2 ** min(self.pto_count, 6))
        self.pto_scheduled_time = self.current_time + rto
        self._add(self.pto_scheduled_time, "PTO_TIMEOUT", None)

    def _schedule_pto(self, override_time=None):
        t = override_time if override_time is not None else (self.current_time + 1.0)
        self.pto_scheduled_time = t
        self._add(t, "PTO_TIMEOUT", None)

    def _handle_pto(self):
        if self.completed:
            return
        self.pto_count += 1
        self.cwnd = max(self.mtu * 2, self.cwnd / 2)

        lost_packets = list(self.unacked_packets.values())
        for pkt in lost_packets:
            self.bytes_in_flight = max(0.0, self.bytes_in_flight - pkt.wire_size)
            del self.unacked_packets[pkt.packet_id]
            for r_id, r_start, r_end in pkt.payload_ranges:
                if r_id in self.server_ranges_in_flight:
                    self.server_ranges_in_flight[r_id] = subtract_intervals(
                        self.server_ranges_in_flight[r_id], [(r_start, r_end)]
                    )

        if not lost_packets:
            self._send_flight()
            return

        if self.active_scheduler in ("TRACE-FLIGHT", "DEADLINE-ONLY"):
            probe_segment = self._select_recovery_segment(lost_packets)
        elif self.active_scheduler == "EARLIEST-MISSING":
            probe_segment = self._select_earliest_missing_segment(lost_packets)
        else:
            probe_segment = lost_packets[0].payload_ranges[0] if lost_packets[0].payload_ranges else None

        if probe_segment is None:
            return

        r_id, r_start, r_end = probe_segment
        send_sz = r_end - r_start
        pc = self._payload_credit()
        if pc <= 0:
            return
        send_sz = min(send_sz, pc)
        if send_sz <= 0:
            return

        probe_id = f"pkt_{self.packet_counter}"; self.packet_counter += 1
        probe = Packet(probe_id, "server", send_sz, [(r_id, r_start, r_start + send_sz)])
        self._transmit_server_packet(probe, purpose="retransmission")

    def _select_recovery_segment(self, lost_packets):
        best_score   = -1.0
        best_segment = None

        for pkt in lost_packets:
            for r_id, r_start, r_end in pkt.payload_ranges:
                r_obj = next((r for r in self.profile.ranges if r.range_id == r_id), None)
                if r_obj is None:
                    continue
                score = recovery_score_segment(
                    range_id=r_id,
                    profile=self.profile,
                    current_time=self.current_time,
                    deadline=self.deadline,
                    rtt=self.rtt,
                    segment_start=r_start,
                    segment_end=r_end,
                    pto_count=self.pto_count,
                    loss_rate=self.loss_rate,
                )
                if score > best_score:
                    best_score   = score
                    best_segment = (r_id, r_start, r_end)

        if best_segment is not None:
            self.recovery_choices.append({
                "time": self.current_time,
                "scheduler": self.active_scheduler,
                "range_id": best_segment[0],
                "start": best_segment[1],
                "end": best_segment[2],
                "score": best_score,
            })
        return best_segment

    def _select_earliest_missing_segment(self, lost_packets):
        offsets = {}
        cursor = 0
        for r in self.profile.ranges:
            offsets[r.range_id] = cursor
            cursor += r.size
        best = None
        best_abs = None
        for pkt in lost_packets:
            for r_id, r_start, r_end in pkt.payload_ranges:
                abs_offset = offsets.get(r_id, 0) + r_start
                if best is None or abs_offset < best_abs:
                    best = (r_id, r_start, r_end)
                    best_abs = abs_offset
        if best is not None:
            self.recovery_choices.append({
                "time": self.current_time,
                "scheduler": self.active_scheduler,
                "range_id": best[0],
                "start": best[1],
                "end": best[2],
                "score": None,
            })
        return best

    def _handle_rx(self, packet):
        if packet.sender == "client":
            self.client_bytes_received_by_server += packet.wire_size

            if self.require_client_hello and packet.p_type in ("Initial", "Initial_Token"):
                seen = self._client_hello_seen.setdefault(packet.p_type, set())
                if getattr(packet, "carries_client_hello", False):
                    seen.add(packet.client_hello_index)
                if len(seen) < self._client_hello_datagrams():
                    return

            if packet.p_type == "Initial_Token":
                self.address_validated = True
                self.retry_done = True
                self.retry_timeout_time = None
                self._send_flight()
                return

            if packet.p_type == "Initial" and self.retry_mode and not self.retry_done:
                if not self.retry_sent:
                    self._send_retry()
                return

            if packet.p_type == "ACK":
                if not self.address_validated:
                    self.address_validated = True

                for r_id, r_start, r_end in packet.payload_ranges:
                    self.server_ranges_acked.setdefault(r_id, []).append((r_start, r_end))

                to_remove = []
                for pid, p in self.unacked_packets.items():
                    p_acked = True
                    for r_id, r_start, r_end in p.payload_ranges:
                        acked_sub = self.server_ranges_acked.get(r_id, [])
                        if not any(s0 <= r_start and s1 >= r_end for s0, s1 in acked_sub):
                            p_acked = False
                            break
                    if p_acked:
                        to_remove.append(pid)

                for pid in to_remove:
                    p = self.unacked_packets.pop(pid)
                    self.bytes_in_flight = max(0.0, self.bytes_in_flight - p.wire_size)
                    self.cwnd = min(
                        self.cwnd + (self.mtu * self.mtu) / self.cwnd,
                        self.profile.total_bytes * 4,
                    )
                    for r_id, r_start, r_end in p.payload_ranges:
                        if r_id in self.server_ranges_in_flight:
                            self.server_ranges_in_flight[r_id] = subtract_intervals(
                                self.server_ranges_in_flight[r_id], [(r_start, r_end)]
                            )

            if self._amp_block_start is not None:
                self.amp_blocked_time += self.current_time - self._amp_block_start
                self._amp_block_start = None

            if not self.retry_mode or self.retry_done:
                self._send_flight()

        else:
            self.server_bytes_received_by_client += packet.wire_size

            self.handshake_timeline.append({
                "time": self.current_time, "event": "rx", "sender": "client",
                "packet_id": packet.packet_id, "p_type": packet.p_type,
                "size": packet.wire_size,
            })

            if packet.p_type == "Retry":
                self.retry_received = True
                self.retry_timeout_time = None
                self._add(self.current_time + 0.001, "SEND_TOKEN_INITIAL", None)
                return

            is_gap = False
            for r_id, r_start, r_end in packet.payload_ranges:
                existing = self.server_ranges_received_by_client.get(r_id, [])
                if existing:
                    max_end = max(iv[1] for iv in existing)
                    if r_start > max_end:
                        is_gap = True
                self.server_ranges_received_by_client.setdefault(r_id, []).append((r_start, r_end))
                self.pending_ack_ranges.append((r_id, r_start, r_end))

            if not self.completed:
                if all(self._is_received(r.range_id) for r in self.profile.ranges):
                    self.trigger_handshake_finished()

            self.acks_pending_count += 1
            if is_gap or self.acks_pending_count >= 2:
                self._send_ack()
            elif self.ack_timer_time is None:
                self.ack_timer_time = self.current_time + 25.0
                self._add(self.ack_timer_time, "ACK_TRIGGER", None)

    def _send_ack(self):
        if not self.pending_ack_ranges:
            return
        aid = f"ack_{self.packet_counter}"; self.packet_counter += 1
        ack = Packet(aid, "client", 60, list(self.pending_ack_ranges), p_type="ACK")
        self._transmit_client_packet(ack)
        self.pending_ack_ranges  = []
        self.acks_pending_count  = 0
        self.ack_timer_time      = None

    def _send_flight(self):
        if self.completed:
            return

        sendable = self._sendable_ranges()
        if not sendable:
            return

        if self.active_scheduler == "TRACE-FLIGHT" and len(sendable) > 1:
            acked_set    = {r.range_id for r in self.profile.ranges if self._is_acked(r.range_id)}
            sendable  = score_crypto_ranges(
                sendable, self.profile, self.current_time,
                self.deadline, self.rtt,
                satisfied_set=acked_set
            )
        elif self.active_scheduler == "DEADLINE-ONLY" and len(sendable) > 1:
            # A shared-deadline urgency factor is common to all ranges and
            # cannot change the order; this ablation is smallest-range-first.
            sendable = sorted(sendable, key=lambda r: r.size)

        coalesce_buf  = []
        coalesce_size = 0

        for r in sendable:
            sz_cap = self._range_size_capped(r.range_id)
            if sz_cap <= 0:
                continue

            acked   = self.server_ranges_acked.get(r.range_id, [])
            inflight = self.server_ranges_in_flight.get(r.range_id, [])
            sent    = merge_intervals(acked + inflight)
            unsent  = subtract_intervals([(0, sz_cap)], sent)

            for g0, g1 in unsent:
                offset = g0
                while offset < g1:
                    cap      = self.mtu - HEADER_BYTES
                    room     = cap - coalesce_size
                    chunk    = min(g1 - offset, room)
                    if chunk <= 0:
                        if coalesce_buf:
                            self._flush_coalesced(coalesce_buf, coalesce_size)
                        coalesce_buf, coalesce_size = [], 0
                        room  = cap
                        chunk = min(g1 - offset, room)
                    coalesce_buf.append((r.range_id, offset, offset + chunk))
                    coalesce_size += chunk
                    offset += chunk

                    if coalesce_size >= cap:
                        self._flush_coalesced(coalesce_buf, coalesce_size)
                        coalesce_buf, coalesce_size = [], 0

        if coalesce_buf:
            self._flush_coalesced(coalesce_buf, coalesce_size)

        self._all_mandatory_sent = self._check_all_mandatory_sent()

    def _flush_coalesced(self, payloads, total_sz):
        pc = self._payload_credit()
        if pc <= 0:
            if self._amp_block_start is None:
                self._amp_block_start = self.current_time
            return

        send_sz = min(total_sz, pc)
        if send_sz <= 0:
            return

        trimmed, mapped = [], 0
        for r_id, s, e in payloads:
            chunk = e - s
            if mapped + chunk <= send_sz:
                trimmed.append((r_id, s, e))
                mapped += chunk
            else:
                rem = send_sz - mapped
                if rem > 0:
                    trimmed.append((r_id, s, s + rem))
                break

        pid = f"pkt_{self.packet_counter}"; self.packet_counter += 1
        pkt = Packet(pid, "server", send_sz, trimmed)
        sent = self._transmit_server_packet(pkt)
        if not sent:
            return

        flight_packets = math.ceil(self.profile.total_bytes / max(1, self.mtu - HEADER_BYTES))
        flight_wire_bytes = self.profile.total_bytes + HEADER_BYTES * flight_packets
        dup = False
        if self.duplicate_mode == "ALL":
            dup = self.duplicate_bytes_sent + pkt.wire_size <= self.redundancy_cap * flight_wire_bytes
        elif self.selective_redundancy_active and self._all_mandatory_sent:
            dup = should_duplicate_packet(
                packet_wire_size     = pkt.wire_size,
                packet_segments      = trimmed,
                duplicate_wire_bytes = self.duplicate_bytes_sent,
                flight_wire_bytes    = flight_wire_bytes,
                redundancy_cap       = self.redundancy_cap,
                loss_rate            = self.loss_rate,
                deadline_slack_ms    = self.deadline - self.current_time,
                estimated_pto_ms     = max(self.rtt * 1.5 + 4 * self.jitter, 100.0),
                loss_model           = self.loss_model,
                burst_loss_gb        = self.burst_loss_gb,
            )

        if dup:
            pc2 = self._payload_credit()
            if pc2 >= send_sz:
                did = f"pkt_{self.packet_counter}"; self.packet_counter += 1
                dup_pkt = Packet(did, "server", send_sz, list(trimmed))
                self._transmit_server_packet(dup_pkt, purpose="duplicate")

    def _send_retry(self):
        retry_payload = min(120, self.mtu - HEADER_BYTES)
        rid = f"retry_{self.packet_counter}"; self.packet_counter += 1
        retry = Packet(rid, "server", retry_payload, [], p_type="Retry")
        if self._transmit_server_packet(retry, purpose="retry", track_recovery=False):
            self.retry_sent = True
            timeout = self.current_time + max(self.rtt * 1.5, 100.0)
            self.retry_timeout_time = timeout
            self._add(timeout, "RETRY_TIMEOUT", None)

    def _handle_retry_timeout(self):
        if self.retry_done or self.retry_received:
            return
        self.retry_sent = False
        self._send_retry()

    def _handle_token_received(self):
        self._send_client_initial_flight(self._required_initial_flight_wire(), p_type="Initial_Token")

    def _client_hello_datagrams(self):
        if self.client_hello_crypto_bytes is None:
            return 1
        return max(1, math.ceil(self.client_hello_crypto_bytes / (self.mtu - HEADER_BYTES)))

    def _native_client_wire(self):
        """Smallest valid client Initial flight that carries the ClientHello."""
        if self.client_hello_crypto_bytes is None:
            return NATIVE_CLIENT_INITIAL_WIRE_BYTES
        n = self._client_hello_datagrams()
        return max(n * NATIVE_CLIENT_INITIAL_WIRE_BYTES,
                   int(self.client_hello_crypto_bytes) + n * HEADER_BYTES)

    def _required_initial_flight_wire(self):
        native = self._native_client_wire()
        if self.initial_flight_target_wire_bytes is not None:
            return max(native, int(math.ceil(self.initial_flight_target_wire_bytes)))
        requested_padding = max(0, int(math.ceil(self.adaptive_padding_bytes)))
        return native + requested_padding

    def _send_client_initial_flight(self, required_total_wire, p_type="Initial"):
        native = self._native_client_wire()
        required_total_wire = max(native, int(math.ceil(required_total_wire)))
        sizes = packetize_initial_flight(required_total_wire, self.mtu)
        n_ch = self._client_hello_datagrams()
        wire_before = self.client_initial_wire_bytes
        for idx, wire_size in enumerate(sizes):
            pid = f"{p_type.lower()}_{idx}_{self.packet_counter}"; self.packet_counter += 1
            p = Packet(pid, "client", wire_size - HEADER_BYTES, [], p_type=p_type)
            p.carries_client_hello = (idx < n_ch)
            p.client_hello_index = idx
            self._transmit_client_packet(p)
        sent_wire = self.client_initial_wire_bytes - wire_before
        if p_type == "Initial" and not self._primary_initial_flight_recorded:
            self.actual_client_initial_wire_bytes = sent_wire
            self.actual_padding_wire_bytes = max(0.0, sent_wire - native)
            self.padding_wire_bytes = self.actual_padding_wire_bytes
            self._primary_initial_flight_recorded = True

    def run_simulation(self):
        self.required_client_wire_bytes = self._required_initial_flight_wire()
        self.requested_padding_wire_bytes = max(
            0.0,
            float(self.required_client_wire_bytes - self._native_client_wire()),
        )
        self.padding_payload_bytes = self.requested_padding_wire_bytes
        self._send_client_initial_flight(self.required_client_wire_bytes, p_type="Initial")

        sim_limit = self.deadline + 2000.0
        while self.events and self.current_time < sim_limit:
            ev = heapq.heappop(self.events)
            self.current_time = ev.time

            if self.completed and not self.events:
                break

            if ev.event_type == "RX_PACKET":
                self._handle_rx(ev.data)
            elif ev.event_type == "PTO_TIMEOUT":
                if (self.pto_scheduled_time is not None and
                        abs(self.current_time - self.pto_scheduled_time) < 0.5):
                    self._handle_pto()
            elif ev.event_type == "ACK_TRIGGER":
                if (self.ack_timer_time is not None and
                        abs(self.current_time - self.ack_timer_time) < 0.5):
                    self._send_ack()
            elif ev.event_type == "SRV_Q_POP":
                self.queue_srv = max(0, self.queue_srv - ev.data)
            elif ev.event_type == "CLI_Q_POP":
                self.queue_cli = max(0, self.queue_cli - ev.data)
            elif ev.event_type == "RETRY_TIMEOUT":
                if (self.retry_timeout_time is not None and
                        abs(self.current_time - self.retry_timeout_time) < 0.5):
                    self._handle_retry_timeout()
            elif ev.event_type == "SEND_TOKEN_INITIAL":
                self._handle_token_received()

        if self._amp_block_start is not None:
            self.amp_blocked_time += self.current_time - self._amp_block_start

        return {
            "completed":              self.completed,
            "completion_time":        self.completion_time,
            "pto_count":              self.pto_count,
            "retransmitted_bytes":    self.retransmitted_wire_bytes,
            "retransmitted_payload_bytes": self.retransmitted_payload_bytes,
            "retransmitted_wire_bytes": self.retransmitted_wire_bytes,
            "duplicate_bytes":        self.duplicate_bytes_sent,
            "duplicate_payload_bytes": self.duplicate_payload_bytes,
            "duplicate_wire_bytes":   self.duplicate_bytes_sent,
            "padding_payload_bytes":  self.padding_payload_bytes,
            "padding_wire_bytes":     self.padding_wire_bytes,
            "requested_padding_wire_bytes": self.requested_padding_wire_bytes,
            "actual_padding_wire_bytes": self.actual_padding_wire_bytes,
            "required_client_wire_bytes": self.required_client_wire_bytes,
            "actual_client_initial_wire_bytes": self.actual_client_initial_wire_bytes,
            "amplification_blocked_time": self.amp_blocked_time,
            "amp_violations":         self.amp_violations,
            "cwnd_violations":        self.cwnd_violations,
            "max_amp_ratio":          self.max_amp_ratio,
            "total_transmitted_bytes": self.total_srv_bytes_sent,
            "total_transmitted_wire_bytes": self.total_srv_bytes_sent + self.total_cli_bytes_sent,
            "queue_drops":            self.queue_drops,
            "original_server_datagrams": self.original_server_datagrams,
            "retransmission_datagrams": self.retransmission_datagrams,
            "duplicate_datagrams": self.duplicate_datagrams,
            "client_initial_datagrams": self.client_initial_datagrams,
            "initial_datagram_min_size_violations": self.initial_datagram_min_size_violations,
            "initial_datagram_mtu_violations": self.initial_datagram_mtu_violations,
            "ack_datagrams": self.ack_datagrams,
            "retry_datagrams": self.retry_datagrams,
            "recovery_choices": list(self.recovery_choices),
        }
