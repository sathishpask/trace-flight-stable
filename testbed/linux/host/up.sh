#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$here"
command -v vagrant >/dev/null || { echo "Vagrant is required" >&2; exit 1; }
[[ -f config.env ]] || cp config.env.example config.env
vagrant up --provider "${TRACE_VAGRANT_PROVIDER:-virtualbox}"
vagrant ssh router -c 'sudo /trace/testbed/linux/router/clear_scenario.sh'
echo "VMs ready. Edit $here/config.env and /trace/testbed/software_lock.json before running measurements."
