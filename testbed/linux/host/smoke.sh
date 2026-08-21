#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
"$here/validate.sh"
# Ten randomized runs exercise multiple configurations without committing to
# the full 67,200-run campaign.
"$here/run_block.sh" B001 10
echo "Smoke run complete. Inspect testbed/raw and measured_connections.csv."
