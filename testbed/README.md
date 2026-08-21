# TRACE-FLIGHT Linux Testbed Dataset

This directory separates **planned emulation conditions** from **measured QUIC
evidence**.  That separation must be preserved in the paper and public archive.

## What is real and what is not

- `dataset/testbed_scenarios.csv` contains 24 conditions selected from the
  existing synthetic stress envelope.  They are labelled
  `source_type=simulation_derived`; they are not Internet measurements.
- `dataset/run_manifest.csv` is a randomized execution plan containing 67,200
  real QUIC runs: 24 scenarios x 4 profiles x 7 mechanisms x 100 repetitions.
- Files named `measured_*.csv` are initially header-only.  Only the Linux
  runner, qlog parser, or pcap parser may populate them, and every populated
  record must use `source_type=testbed_measured`.
- `dataset/crypto_profiles_initial.csv` contains the old assumed flight sizes.
  It is provided only to bootstrap configuration.  It has
  `use_for_final_claims=false` and must be replaced by observed values in
  `measured_crypto_profiles.csv`.

## Recommended execution order

1. Build and record exact commits for the QUIC stack, TLS backend, PQ provider,
   kernel, experiment scripts, and configuration in `software_lock.json`.
2. Run one classical and one PQ connection without impairment.  Confirm that
   qlog and pcap expose Initial/Handshake CRYPTO sizes and handshake timings.
3. Populate `measured_crypto_profiles.csv` from these captures.  Do not copy
   assumed sizes into this file.
4. Execute the first two repetitions of every cell as a smoke phase.
5. Inspect amplification accounting, MTU, qlog, pcap, and failure logs.
6. Execute manifest blocks in `run_order`; blocks contain at most 1,000 runs.
7. Never delete failed runs.  Record `execution_status` and `failure_reason`.
8. Verify realized RTT/loss/throughput and record them under `observed_*`.

## Dataset files

| File | Role |
|---|---|
| `testbed_scenarios.csv` | Configured Linux emulation conditions |
| `run_manifest.csv` | Randomized and blocked execution order |
| `crypto_profiles_initial.csv` | Non-measured bootstrap assumptions |
| `measured_crypto_profiles.csv` | qlog/pcap-derived real flight profiles |
| `measured_connections.csv` | One result row per attempted connection |
| `measured_events.csv` | Normalized event-level trace table |
| `provenance.json` | Source hash and classification |
| `../dataset_validation_report.md` | Coverage and uniqueness gate |

Raw qlog, pcap, keylog, stdout, and stderr files should be stored outside the
CSV directory under paths such as:

```text
testbed/raw/<block_id>/<run_id>/client.qlog
testbed/raw/<block_id>/<run_id>/server.qlog
testbed/raw/<block_id>/<run_id>/capture.pcapng
testbed/raw/<block_id>/<run_id>/tls.keys
testbed/raw/<block_id>/<run_id>/stdout.log
testbed/raw/<block_id>/<run_id>/stderr.log
```

The corresponding relative paths belong in `measured_connections.csv`.

## Linux emulation interpretation

`netem_delay_spec` records one-way emulation delay, approximately half the
source RTT.  Independent loss maps directly to seeded random loss.  The source
dataset does not contain a complete Gilbert--Elliott transition matrix, so its
burst-loss scenarios are explicitly marked as correlated-loss approximations.
Do not claim that these reproduce measured Internet burst processes.

The testbed must measure the realized path independently.  Configured and
observed columns must not be conflated.

## Regeneration

From the artifact root:

```bash
python -m experiments.prepare_linux_testbed_dataset
python -m pytest tests/test_testbed_dataset.py -q
```

Generation is deterministic.  The source and selection information is stored
in `dataset/provenance.json`.

## Three-VM execution harness

The `linux/` directory contains a Vagrant/VirtualBox topology:

```text
client 10.10.1.2 <---> 10.10.1.1 router 10.10.2.1 <---> 10.10.2.2 server
```

On a Linux host with Vagrant and VirtualBox installed:

```bash
cd testbed/linux
./host/up.sh
cp config.env.example config.env       # already done automatically if absent
# Install the patched binaries in the client/server VMs and edit config.env.
# Complete ../software_lock.json with exact versions and commits.
./host/validate.sh
./host/smoke.sh
./host/run_block.sh B001               # execute a complete block
./host/run_block.sh B002
./host/run_all.sh                      # resume-safe execution of all blocks
```

The VM harness does not pretend that stock ngtcp2 implements TRACE-FLIGHT.
The paths in `config.env` must refer to real QUIC binaries satisfying the
contracts in `linux/adapters/`.  The client contract requires `--profile` and
`--initial-policy`; supported policies are `default`, `fixed_2400`,
`fixed_3600`, `retry`, `stored_token`, `oracle_adaptive`, and
`estimated_adaptive`.  Both endpoints must emit qlog and result JSON.

The standardized result JSON may contain only measurements obtained by the
instrumented endpoints.  `record_result.py` imports an allow-listed set of
fields and marks a row `measured_complete` only when client Initial bytes,
server-flight bytes, server-flight completion, and TLS completion are present.
Otherwise the attempted run remains `measured_partial`, `captured_unparsed`,
or `failed`; missing values are never copied from configured conditions.

The `stored_token` policy requires an untimed setup connection for every
profile, and `estimated_adaptive` requires a prior-connection cache.  The
patched client must keep these materials in the supplied `--state-dir`.
Setup connections must be logged separately and must not be counted among the
100 measured repetitions.  The oracle policy reads only the real sizes in
`measured_crypto_profiles.csv`, never `crypto_profiles_initial.csv`.

The router applies equal impairments on both directions.  It converts an
end-to-end loss probability $p$ to the per-direction value
`1 - sqrt(1-p)` so the combined probability remains approximately $p$.
Every run receives a deterministic netem seed.

Failed runs are retained and appended with a failure reason. Completed or
failed run IDs are skipped when resuming a block, and duplicate measured
`run_id` values are refused. Use a new manifest/version for intentional reruns
rather than overwriting evidence.

## Admissible manuscript claim after execution

An accurate statement is:

> Testbed conditions were selected from a preregistered synthetic stress
> envelope. Transport outcomes, realized path statistics, and cryptographic
> flight sizes were measured from real QUIC executions and retained with qlog
> and packet-capture provenance.

Do not describe the 24 configured scenarios as real Internet paths.
