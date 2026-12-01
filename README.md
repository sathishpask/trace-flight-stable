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
python -m experiments.run_nonoracle                 # non-oracle Initial-budget variants
python -m experiments.run_nonoracle --realistic-ch  # same, realistic PQ ClientHello
python -m experiments.analyze_nonoracle             # paired, path-cluster bootstrap
python -m experiments.analyze_nonoracle --ch
python -m experiments.run_revision_sensitivity all  # realistic CH, compression, measured sizes
python -m experiments.run_revision_sensitivity measured-pathmtu  # submitted window model
python -m experiments.measure_handshake_sizes       # TLS 1.3 sizes with OpenSSL 3.5
python -m experiments.analyze_testbed               # EC2 real-stack results
python experiments/replay_testbed_in_simulator.py   # same grid in the simulator
python -m experiments.make_manuscript_tables        # LaTeX rows for every results table
python -m experiments.update_manuscript_tables      # write them into the manuscript
```

Simulator model (all defaults are the revised model; each has an option
that reproduces the submitted version):

- The server acts on a client Initial flight only after the datagram(s)
  carrying the ClientHello arrive (`Simulator.require_client_hello`,
  default `True`).
- Handshake datagrams are `min(path MTU, 1200)` bytes, so the initial
  congestion window is 12,000 bytes (RFC 9000 Section 14, RFC 9002 Section
  7.2).  A path row with `handshake_datagram_bytes = 0` uses the path MTU
  instead (window up to 14,720 bytes).
- Each direction has its own Gilbert-Elliott loss chain and random stream,
  started from the stationary distribution, and all random streams are keyed
  by path and seed (`Simulator.shared_loss_chain`, default `False`).

## Real-stack testbed (`testbed/aws`)

Scripts that build ngtcp2 with OpenSSL 3.5.9 (native ML-KEM/ML-DSA) on
Ubuntu 24.04 EC2 instances, patch the example client (ClientHello padding
extension and handshake timing), start one server per measured
configuration, emulate paths with netem, and run the randomized handshake
grid.  `testbed/aws/results/` holds the raw per-handshake CSVs, run logs and
the exact software commits.  Test PKI private keys are not committed;
regenerate them with `experiments.measure_handshake_sizes`.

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
- `experiments/results/testbed_summary.csv`, `testbed_paired.csv`, `testbed_by_rtt.csv`
- `experiments/results/testbed_vs_simulator.csv`
- `testbed/aws/results/` (raw real-stack handshake records)
- `testbed/dataset/` and `testbed/dataset_validation_report.md`: scenario
  manifest for an earlier single-host netem harness that was never run;
  its measurement files are header-only.  The real-stack results used in
  the paper are in `testbed/aws/results/`.

## Metric Rules

Deadline Completion Rate is `mean(deadline_met)`.

Deadline-success latency is calculated only over rows where
`deadline_met == True`.

CFB is recorded as a predictor and never truncates the transport flight in the
main mechanism sweep.
