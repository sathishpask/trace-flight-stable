# Validation Report: TRACE-FLIGHT Pilot

Status: **PASSED**
Total pilot rows: 12800
DCR: 0.8921
Eventual completion rate: 0.9962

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
- DCR: 0.9187
- Eventual completion: 0.9988
- Deadline-success median/p95/p99 latency: 84.90759591382992/222.72989043728336/275.9071267163394
- Mean requested/actual padding wire bytes: 2245.00/2578.68
- Mean duplicate wire bytes: 0.00
- Mean PTO count: 0.1306

### A2: Completion-aware recovery scheduler
- DCR: 0.8862
- Eventual completion: 0.9938
- Deadline-success median/p95/p99 latency: 121.65604908999823/264.84756291287783/292.1716655461234
- Mean requested/actual padding wire bytes: 0.00/0.00
- Mean duplicate wire bytes: 0.00
- Mean PTO count: 0.1113

### A3: Full TRACE-FLIGHT
- DCR: 0.9194
- Eventual completion: 0.9988
- Deadline-success median/p95/p99 latency: 84.71375416013007/220.14134148995234/275.2978737552294
- Mean requested/actual padding wire bytes: 2245.00/2578.68
- Mean duplicate wire bytes: 35.93
- Mean PTO count: 0.1275

### B1: Default QUIC
- DCR: 0.8838
- Eventual completion: 0.9938
- Deadline-success median/p95/p99 latency: 121.45899424787764/264.98853248070134/293.0049036875987
- Mean requested/actual padding wire bytes: 0.00/0.00
- Mean duplicate wire bytes: 0.00
- Mean PTO count: 0.1125

### B2: Fixed 2,400-byte Initial flight
- DCR: 0.9219
- Eventual completion: 1.0000
- Deadline-success median/p95/p99 latency: 113.74613139532624/259.54070132469855/279.9161560521606
- Mean requested/actual padding wire bytes: 1200.00/1200.00
- Mean duplicate wire bytes: 0.00
- Mean PTO count: 0.0925

### B3: Fixed 3,600-byte Initial flight
- DCR: 0.9062
- Eventual completion: 0.9994
- Deadline-success median/p95/p99 latency: 88.57112781000495/252.0441886649971/281.9092628395867
- Mean requested/actual padding wire bytes: 2400.00/2400.00
- Mean duplicate wire bytes: 0.00
- Mean PTO count: 0.1506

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
