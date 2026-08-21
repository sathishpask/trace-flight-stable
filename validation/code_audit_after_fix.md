# TRACE-FLIGHT Code Audit After Fix

## Repairs Completed

1. Added `validation/frozen_specification.md` and made it the metric reference.

2. Repaired metric evaluation so result rows distinguish
   `eventually_completed`, `deadline_met`, `completion_time_ms`, and
   `censor_time_ms`.

3. Repaired CFB estimation to use deadline success through
   `evaluate_metrics`, carry Wilson lower-bound metadata, and preserve CFB
   bounds.

4. Removed CFB transport truncation from the pilot and full mechanism sweeps.
   CFB is now saved as predictor metadata only.

5. Reworked Retry so the server sends a Retry datagram only after receiving the
   client Initial, and the client sends token-bearing Initial only after
   receiving Retry.

6. Retry datagrams now use normal MTU, serialization, queue, loss, and byte
   accounting paths.

7. Removed receiver-ground-truth access from TRACE-FLIGHT scheduling and
   recovery selection. Recovery now scores declared-lost segments from
   sender-visible state.

8. Added recovery choice audit records to simulator state.

9. Added explicit payload/wire/datagram counters for padding, duplicate bytes,
   retransmissions, client Initials, ACKs, and server packets.

10. Accounted for client queue drops instead of silently dropping client
    datagrams.

11. Enforced duplicate wire-byte caps for duplicate-all and selective
    redundancy.

12. B6 was later removed from the main mechanism list after effective-behavior
    validation showed it remained identical to B1 in the saved paired outcomes.

13. Centralized mechanism definitions, result schemas, CFB cache generation,
    and baseline hashes in `experiments/common.py`.

14. Rebuilt pilot validation to check deadline metrics, duplicate primary keys,
    missing schema fields, missing required values, CFB boundaries, hash
    collisions, duplicate cap violations, RNG contamination, same-seed
    reproducibility, and different-seed diversity.

15. Rebuilt full sweep generation to write the required result fields and to
    avoid stale output files.

16. Confined dataset generation to the stable workspace.

17. Confined figure generation to `figures/` inside the stable workspace.

18. Updated plotting code to use `deadline_met` for DCR and
    deadline-success-only latency for deadline-success latency plots.

19. Added `validation/figure_provenance.csv` generation.

20. Added paired statistical comparison generation in
    `experiments/analyze_results.py`.

21. Added manuscript consistency validation. No manuscript exists in this
    stable workspace, so the generated report records that limitation.

22. Added `python -m experiments.run_pipeline` as the single reproducibility
    command.

23. Expanded tests from 11 files to include schema, Retry, CFB, scheduler,
    queue-drop, duplicate-cap, provenance, and deadline-integrity checks.

24. Expanded `validation/golden_scenarios.yaml` to 19 deterministic golden
    scenarios.

## Remaining Limitations

- The simulator models server-flight delivery, not complete QUIC handshake
  completion.
- ACK sizing is abstracted rather than packet-number-space exact.
- Congestion control is intentionally simplified.
- CFB trial counts are practical simulation counts, not formal proof.
- The included manuscript source is a claims summary rather than a complete
  paper PDF.
