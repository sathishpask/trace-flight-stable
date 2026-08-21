#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
"$here/validate.sh"
for number in $(seq -w 1 68); do
  block="B$(printf '%03d' "$((10#$number))")"
  echo "=== $block ==="
  "$here/run_block.sh" "$block"
done
echo "All unattempted manifest runs have been processed."
