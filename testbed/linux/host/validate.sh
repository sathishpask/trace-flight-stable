#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$here"
[[ -f config.env ]] || { echo "config.env is missing" >&2; exit 1; }
# shellcheck disable=SC1091
source config.env

for node in client router server; do
  vagrant status "$node" --machine-readable | grep -q ',state,running' || {
    echo "$node is not running" >&2; exit 1;
  }
done

vagrant ssh client -c 'ping -c 2 -W 2 10.10.2.2 >/dev/null'
vagrant ssh server -c 'ping -c 2 -W 2 10.10.1.2 >/dev/null'
vagrant ssh client -c "test -x '$TRACE_QUIC_CLIENT_BIN'" || {
  echo "patched QUIC client missing: $TRACE_QUIC_CLIENT_BIN" >&2; exit 1;
}
vagrant ssh server -c "test -x '$TRACE_QUIC_SERVER_BIN'" || {
  echo "PQ-capable QUIC server missing: $TRACE_QUIC_SERVER_BIN" >&2; exit 1;
}

python3 - "$here/../software_lock.json" <<'PY'
import json, sys
with open(sys.argv[1], encoding='utf-8') as f: data=json.load(f)
if data.get('status') == 'MUST_BE_COMPLETED_BEFORE_MEASUREMENT':
    raise SystemExit('software_lock.json has not been completed')
required=['operating_system','kernel','quic_implementation','quic_commit','tls_backend','tls_version']
missing=[key for key in required if not data.get(key)]
if missing: raise SystemExit('software_lock.json missing: '+', '.join(missing))
PY

vagrant ssh router -c 'sudo /trace/testbed/linux/router/apply_scenario.sh S01 12345 && tc -s qdisc show'
vagrant ssh router -c 'sudo /trace/testbed/linux/router/clear_scenario.sh'
echo "Environment validation passed."
