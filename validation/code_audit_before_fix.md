# TRACE-FLIGHT Code Audit Before Fix

Audit performed inside `E:\Project\trace\trace-flight-stable`.

## Files Inspected

Source:

- `traceflight/models.py`
- `traceflight/transport.py`
- `traceflight/algorithms.py`
- `traceflight/metrics.py`
- `traceflight/link.py`

Experiments and plotting:

- `experiments/generate_paths.py`
- `experiments/run_pilot.py`
- `experiments/run_full.py`
- `experiments/generate_figures.py`
- `experiments/dataset/raw_paths.csv`
- `experiments/dataset/synthetic_paths.csv`
- `experiments/results/pilot_results.csv`
- `experiments/results/pq_flighttrace.csv`
- `experiments/results/baseline_config_hashes.csv`
- `experiments/results/fig2_timeline.json`
- `experiments/results/fig7_validation.csv`
- `experiments/results/fig7_convergence.csv`

Tests and validation:

- `tests/test_amplification.py`
- `tests/test_baselines.py`
- `tests/test_cfb.py`
- `tests/test_deadline.py`
- `tests/test_golden_scenarios.py`
- `tests/test_intervals.py`
- `tests/test_packetization.py`
- `tests/test_padding.py`
- `tests/test_plot_provenance.py`
- `tests/test_recovery.py`
- `tests/test_rng.py`
- `validation/golden_scenarios.yaml`
- `validation/validation_report.md`
- `validation/validation_report.json`

No `manuscript/`, `figures/`, `figs/`, `README.md`, `requirements.txt`,
`pyproject.toml`, or `environment.yml` file existed in the stable workspace.

## Findings

1. `experiments/run_pilot.py` reported DCR from `completed`, so late
   completions were counted as deadline successes.

2. `experiments/run_full.py` saved `completed` but did not save
   `eventually_completed`, `deadline_met`, or `censor_time_ms`.

3. `experiments/generate_figures.py` used `completed` for DCR heatmaps,
   calibration, ablations, and scheduler plots.

4. Existing validation reports showed p95 latencies above the 300 ms deadline
   while labelling the adjacent rate as DCR, proving eventual completion and
   deadline completion were mixed.

5. `traceflight/algorithms.py::estimate_cfb` counted CFB success from
   `result["completed"]` instead of deadline success.

6. CFB returned only `(cfb, probability)`, losing Wilson lower bound, trial
   count, reliability, deadline, and prediction mechanism provenance.

7. `experiments/run_pilot.py` and `experiments/run_full.py` applied CFB as
   `sim.max_server_flight_bytes` for A3, which truncated the actual
   cryptographic flight and could make TRACE-FLIGHT easier than the baselines.

8. CFB was recomputed in each runner and not saved as a reusable cache keyed by
   path, profile, deadline, reliability, and prediction mechanism.

9. Retry was partly modelled by synthetic `RETRY_TIMEOUT` and
   `TOKEN_RECEIVED` events rather than by a Retry datagram travelling through
   the normal queue, serialization, loss, and receive path.

10. Retry loss was not represented; a Retry effectively caused token receipt
    even when the simulated link would have dropped it.

11. TRACE-FLIGHT recovery scoring read
    `server_ranges_received_by_client`, a receiver-ground-truth oracle not
    available to the sender.

12. TRACE-FLIGHT initial scheduling also mixed acknowledged state with
    receiver-ground-truth state.

13. The recovery scheduler did not record selected recovery segments, making it
    impossible to audit its decisions from result artifacts.

14. B1 and B6 were configured differently in name but used effectively the same
    normal-flight and PTO behaviour in common cases.

15. `duplicate_bytes`, `retransmitted_bytes`, and `total_transmitted_bytes`
    were wire-byte counters with names that did not say wire bytes.

16. The result CSVs lacked required fields including padding wire bytes,
    duplicate payload/wire bytes, retransmitted payload/wire bytes, datagram
    counts, CFB Wilson lower bound, CFB trials, and deadline fields.

17. Server duplicate-byte cap was not validated in the pilot gate.

18. Client queue drops were silently ignored in `_transmit_client_packet`.

19. `experiments/generate_paths.py` attempted to read an archived dataset
    outside the stable workspace, violating the workspace boundary.

20. `experiments/generate_figures.py` wrote figures outside the stable
    workspace by deriving `FIGS_DIR` two directories above `experiments`.

21. Plot provenance was not written.

22. Plot code did not import the simulator, which was correct, but it did not
    enforce the no-hard-coded-result-values rule.

23. Existing tests covered only a subset of the requested 35 behaviours. Weak
    areas included Retry ordering, CSV schema, deadline-success latency, no
    receiver oracle, baseline hash collisions, client queue drops, CFB deadline
    semantics, and full pipeline execution.

24. Existing golden scenarios file listed only 12 scenarios, not the requested
    19.

25. There was no single `python -m experiments.run_pipeline` command to run the
    full reproducibility flow.

26. There was no manuscript to audit; this must be reported as a limitation
    rather than silently passing manuscript consistency.
