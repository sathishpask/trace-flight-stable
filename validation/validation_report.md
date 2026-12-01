# Validation Report: TRACE-FLIGHT Pilot

Status: **PASSED**
Total pilot rows: 12800
DCR: 0.8938
Eventual completion rate: 0.9924

## Gate Checks

| Check | Value | Target |
| --- | ---: | ---: |
| MTU violations | 0 | 0 |
| Initial datagram min-size violations | 0 | 0 |
| Initial datagram MTU violations | 0 | 0 |
| Amplification violations | 0 | 0 |
| CWND violations | 0 | 0 |
| Duplicate cap violations | 0 | 0 |
| CFB boundary violations | 0 | 0 |
| CFB reliability violations | 0 | 0 |
| CFB infeasible marking violations | 0 | 0 |
| Baseline hash collisions | 0 | 0 |
| Duplicate primary keys | 0 | 0 |
| Missing CSV fields | 0 | 0 |
| Missing required values | 0 | 0 |
| Same-seed reproducibility failures | 0 | 0 |
| Different-seed diversity failures | 0 | 0 |
| Global RNG contamination | 0 | 0 |
| deadline_met but completion > deadline | 0 | 0 |
| deadline_met but not eventual | 0 | 0 |

## Mechanism Summary

### A1: Adaptive padding
- DCR: 0.9356
- Eventual completion: 0.9950
- Deadline-success median/p95/p99 latency: 83.56084603053026/226.81941147164443/278.0857337448989
- Mean requested/actual padding wire bytes: 2262.00/3000.00
- Mean duplicate wire bytes: 0.00
- Mean PTO count: 0.1056

### A2: Completion-aware recovery scheduler
- DCR: 0.8831
- Eventual completion: 0.9931
- Deadline-success median/p95/p99 latency: 133.16733187192546/262.6442999984228/288.67464566932256
- Mean requested/actual padding wire bytes: 0.00/0.00
- Mean duplicate wire bytes: 0.00
- Mean PTO count: 0.1113

### A3: Full TRACE-FLIGHT
- DCR: 0.9381
- Eventual completion: 0.9950
- Deadline-success median/p95/p99 latency: 83.64143449974793/227.09010871166953/276.5813331365325
- Mean requested/actual padding wire bytes: 2262.00/3000.00
- Mean duplicate wire bytes: 47.37
- Mean PTO count: 0.1031

### B1: Default QUIC
- DCR: 0.8844
- Eventual completion: 0.9931
- Deadline-success median/p95/p99 latency: 133.27642577195417/264.3321360019453/288.68387021162766
- Mean requested/actual padding wire bytes: 0.00/0.00
- Mean duplicate wire bytes: 0.00
- Mean PTO count: 0.1119

### B2: Fixed 2,400-byte Initial flight
- DCR: 0.9256
- Eventual completion: 0.9950
- Deadline-success median/p95/p99 latency: 130.88648008491901/265.6720761715525/283.8899507636933
- Mean requested/actual padding wire bytes: 1200.00/1200.00
- Mean duplicate wire bytes: 0.00
- Mean PTO count: 0.1056

### B3: Fixed 3,600-byte Initial flight
- DCR: 0.9325
- Eventual completion: 0.9950
- Deadline-success median/p95/p99 latency: 93.39590177764146/255.94445214062299/276.9568676535131
- Mean requested/actual padding wire bytes: 2400.00/2400.00
- Mean duplicate wire bytes: 0.00
- Mean PTO count: 0.1056

### B4: Retry
- DCR: 0.8612
- Eventual completion: 0.9800
- Deadline-success median/p95/p99 latency: 146.39854483408192/270.50529028589375/287.38267551971575
- Mean requested/actual padding wire bytes: 0.00/0.00
- Mean duplicate wire bytes: 0.00
- Mean PTO count: 0.1113

### B5: Duplicate-all
- DCR: 0.7900
- Eventual completion: 0.9931
- Deadline-success median/p95/p99 latency: 129.58573536237765/280.39402486194325/297.1491398604726
- Mean requested/actual padding wire bytes: 0.00/0.00
- Mean duplicate wire bytes: 7402.46
- Mean PTO count: 0.0650
