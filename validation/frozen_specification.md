# TRACE-FLIGHT Frozen Specification

This file freezes the experiment semantics used by the repaired TRACE-FLIGHT
package. It is the authority for simulator outputs, validation, figures, and
manuscript checks.

## Primary Measured Outcome

The primary measured outcome is complete delivery of the server cryptographic
flight to the client.

This project must not call the primary outcome full QUIC handshake completion
unless Client Finished and server confirmation are explicitly modelled. They
are not modelled in the current simulator.

## Completion Fields

`eventually_completed` is true when the complete modelled server cryptographic
flight reaches the client.

`deadline_met` is true only when `eventually_completed` is true and
`completion_time_ms <= deadline_ms`.

`completion_time_ms` is the observed completion time when
`eventually_completed` is true. It is empty for non-completions.

`censor_time_ms` is the experiment deadline for incomplete or late connections.
It is also recorded on successful rows so downstream code can use a single
schema without inventing penalty latencies.

## Deadline Completion Rate

Deadline Completion Rate is:

`DCR = mean(deadline_met)`

DCR must never be calculated from `eventually_completed`.

## Conditional Latency

Median, p95, and p99 latency labelled deadline-success latency are calculated
only over rows where `deadline_met == True`.

Latency among all eventual completions may be reported only when clearly
labelled as eventual-completion latency.

Censored failures and late completions must not be combined with arbitrary
penalty latency values.

## Cryptographic Flight Boundary

`CFB(path, deadline, reliability)` is the largest cryptographic flight byte
count `B` satisfying:

`150 <= B <= profile.total_bytes`

and:

`WilsonLowerBound(P(completion within deadline)) >= reliability`

CFB success uses `deadline_met`, not eventual completion. CFB is a predictor and
calibration quantity; it must not truncate the transport flight in the primary
mechanism sweep.

## Adaptive Padding

Adaptive padding funds the legitimate server pre-validation transmission
budget:

```text
payload_per_packet = mtu - header_bytes
server_packets = ceil(server_crypto_bytes / payload_per_packet)
server_wire_bytes = server_crypto_bytes + server_packets * header_bytes
required_client_wire = ceil((server_wire_bytes + safety_margin) / 3)
padding = min(padding_cap, max(0, required_client_wire - native_client_wire))
```

The required client wire budget is passed to canonical QUIC Initial
packetization. Every client Initial or Initial-with-token datagram must satisfy:

`1200 <= wire_size <= path_mtu`

Packetization chooses the minimum datagram count `ceil(required_client_wire /
path_mtu)`, then rounds the actual transmitted Initial flight up only as much
as needed so every datagram is at least 1,200 bytes.

Result rows record requested padding wire bytes, actual padding wire bytes,
required client wire bytes, actual client Initial-flight wire bytes, Initial
datagram counts, and Initial datagram min-size/MTU violation counters.

The fixed padding baselines are total client Initial-flight targets:

`B2 = 2400` wire bytes

`B3 = 3600` wire bytes

## Transport Invariants

Every client and server datagram wire size is less than or equal to the path
MTU. Every datagram carrying a client QUIC Initial packet is also at least
1,200 wire bytes.

Before address validation:

`server_bytes_sent <= 3 * client_bytes_received_by_server`

`bytes_in_flight <= congestion_window`

Duplicate wire bytes are bounded by the configured redundancy cap.

Schedulers may use only sender-visible state: acknowledged intervals,
outstanding intervals, declared-lost intervals, send timestamps, PTO count,
estimated loss, RTT estimate, deadline slack, dependency graph, and
cryptographic range size.

Schedulers must not read `server_ranges_received_by_client` or any other
receiver-ground-truth variable.

The same seed must reproduce exactly.

Different seeds must produce variation under stochastic loss.

CFB must never exceed `profile.total_bytes`.

All plotted values must originate from saved result files.
