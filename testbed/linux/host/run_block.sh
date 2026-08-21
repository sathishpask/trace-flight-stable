#!/usr/bin/env bash
set -euo pipefail
block="${1:?usage: run_block.sh BLOCK_ID [MAX_RUNS]}"
max_runs="${2:-0}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$here"
vagrant ssh client -c "/trace/testbed/linux/client/run_block.sh '$block' '$max_runs'"
