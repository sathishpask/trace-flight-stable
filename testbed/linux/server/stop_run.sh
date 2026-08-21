#!/usr/bin/env bash
set -euo pipefail
run_id="${1:?run_id}"
out="/trace/testbed/raw/$run_id"
for name in server server-tcpdump; do
  pidfile="$out/$name.pid"
  if [[ -f "$pidfile" ]]; then
    sudo kill "$(cat "$pidfile")" 2>/dev/null || true
  fi
done
sleep 0.1
