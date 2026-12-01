# Validation Report: TRACE-FLIGHT Pilot

Status: **PASSED**
Total pilot rows: 12800
DCR: 0.8934
Eventual completion rate: 0.9951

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
- DCR: 0.9213
- Eventual completion: 0.9969
- Deadline-success median/p95/p99 latency: 82.4188882772712/223.8722584038195/281.1146634153802
- Mean requested/actual padding wire bytes: 2245.00/2578.68
- Mean duplicate wire bytes: 0.00
- Mean PTO count: 0.1269

### A2: Completion-aware recovery scheduler
- DCR: 0.8862
- Eventual completion: 0.9938
- Deadline-success median/p95/p99 latency: 121.65604908999823/264.84756291287783/292.1716655461234
- Mean requested/actual padding wire bytes: 0.00/0.00
- Mean duplicate wire bytes: 0.00
- Mean PTO count: 0.1113

### A3: Full TRACE-FLIGHT
- DCR: 0.9237
- Eventual completion: 0.9969
- Deadline-success median/p95/p99 latency: 82.45280956796134/220.75610874545828/279.13327297742904
- Mean requested/actual padding wire bytes: 2245.00/2578.68
- Mean duplicate wire bytes: 33.47
- Mean PTO count: 0.1225

### B1: Default QUIC
- DCR: 0.8838
- Eventual completion: 0.9938
- Deadline-success median/p95/p99 latency: 121.45899424787764/264.98853248070134/293.0049036875987
- Mean requested/actual padding wire bytes: 0.00/0.00
- Mean duplicate wire bytes: 0.00
- Mean PTO count: 0.1125

### B2: Fixed 2,400-byte Initial flight
- DCR: 0.9206
- Eventual completion: 0.9975
- Deadline-success median/p95/p99 latency: 115.56542587844558/262.2572971582469/283.7239759416533
- Mean requested/actual padding wire bytes: 1200.00/1200.00
- Mean duplicate wire bytes: 0.00
- Mean PTO count: 0.0912

### B3: Fixed 3,600-byte Initial flight
- DCR: 0.9106
- Eventual completion: 0.9969
- Deadline-success median/p95/p99 latency: 87.69412177671961/254.05108097781894/283.0983316002698
- Mean requested/actual padding wire bytes: 2400.00/2400.00
- Mean duplicate wire bytes: 0.00
- Mean PTO count: 0.1419

### B4: Retry
- DCR: 0.8562
- Eventual completion: 0.9925
- Deadline-success median/p95/p99 latency: 144.21998750718282/267.47613914206846/287.7525856112677
- Mean requested/actual padding wire bytes: 0.00/0.00
- Mean duplicate wire bytes: 0.00
- Mean PTO count: 0.1325

### B5: Duplicate-all
- DCR: 0.8444
- Eventual completion: 0.9925
- Deadline-success median/p95/p99 latency: 140.6360793051811/271.29440985881615/288.81110484200013
- Mean requested/actual padding wire bytes: 0.00/0.00
- Mean duplicate wire bytes: 7706.37
- Mean PTO count: 0.0394
