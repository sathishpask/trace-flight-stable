# Linux Testbed Dataset Validation

Status: **PASSED**

Synthetic source rows: 500
Selected scenarios: 24
Planned executions: 67200
Unique run IDs: 67200
Repetitions per scenario/profile/mechanism: 100
Loss-model coverage: {'gilbert_elliott': 12, 'independent': 12}

Provenance rule: scenario inputs are `simulation_derived`; only records
captured by the Linux runner may be labelled `testbed_measured`.

The assumed crypto profile file is not admissible as final measured evidence.
It must be replaced by qlog/pcap-derived values in `measured_crypto_profiles.csv`.
