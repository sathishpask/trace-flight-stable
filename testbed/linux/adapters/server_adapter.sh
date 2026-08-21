#!/usr/bin/env bash
set -euo pipefail

run_id="${1:?run_id}"; profile="${2:?profile}"; policy="${3:?policy}"
bind_ip="${4:?bind_ip}"; port="${5:?port}"; out="${6:?output_dir}"
binary="${TRACE_QUIC_SERVER_BIN:-}"

[[ -x "$binary" ]] || {
  echo "TRACE_QUIC_SERVER_BIN is not an executable PQ-capable QUIC server" >&2
  exit 78
}
mkdir -p "$out"

exec "$binary" \
  --bind "$bind_ip" --port "$port" --profile "$profile" --test-policy "$policy" \
  --qlog "$out/server.qlog" --keylog "$out/server-tls.keys" \
  --result-json "$out/server-result.json" \
  --run-id "$run_id"
