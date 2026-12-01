# TRACE-FLIGHT Stable

TRACE-FLIGHT is a deterministic simulation package for studying delivery of a
server cryptographic flight under QUIC-like anti-amplification, congestion,
loss, Retry, padding, recovery scheduling, and redundancy constraints.

The primary outcome is delivery of the modelled server cryptographic flight to
the client. It is not full QUIC handshake completion because Client Finished and
server confirmation are not modelled.

## Reproduce

From this directory:

```bash
python -m experiments.run_pipeline
```

The pipeline performs:

1. Environment check
2. Dataset preparation
3. Linux testbed execution-dataset preparation
4. Unit and integration tests
5. Pilot sweep and validation gate
6. CFB precomputation
7. Full 160,000-row sweep
8. Paired statistical analysis
9. Counterfactual deadline-threshold sensitivity analysis
10. Figure generation from saved files
11. Manuscript consistency validation

## Revision analyses

```bash
python -m experiments.run_nonoracle          # non-oracle Initial-budget variants
python -m experiments.analyze_nonoracle      # paired, path-cluster bootstrap
python -m experiments.make_manuscript_tables # LaTeX rows for every results table
```

The server acts on a client Initial flight only after the datagram carrying
the ClientHello arrives (`Simulator.require_client_hello`, default `True`).
Set it to `False` to reproduce the submitted-version semantics.

## Key Outputs

- `validation/frozen_specification.md`
- `validation/code_audit_before_fix.md`
- `validation/code_audit_after_fix.md`
- `validation/pytest_output.txt`
- `validation/validation_report.md`
- `validation/validation_report.json`
- `validation/manuscript_consistency_report.md`
- `validation/figure_provenance.csv`
- `experiments/results/pilot_results.csv`
- `experiments/results/pq_flighttrace.csv`
- `experiments/results/baseline_config_hashes.csv`
- `experiments/results/statistical_comparisons.csv`
- `experiments/results/deadline_sensitivity.csv`
- `validation/effective_behavior_report.json`
- `manuscript/claims_summary.md`
- `testbed/dataset/testbed_scenarios.csv`
- `testbed/dataset/run_manifest.csv`
- `testbed/dataset/measured_connections.csv` (header-only until Linux runs)
- `testbed/dataset/measured_crypto_profiles.csv` (header-only until capture parsing)
- `testbed/dataset_validation_report.md`

## Metric Rules

Deadline Completion Rate is `mean(deadline_met)`.

Deadline-success latency is calculated only over rows where
`deadline_met == True`.

CFB is recorded as a predictor and never truncates the transport flight in the
main mechanism sweep.
