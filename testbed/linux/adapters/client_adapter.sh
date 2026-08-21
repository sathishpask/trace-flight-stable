#!/usr/bin/env bash
set -euo pipefail

run_id="${1:?run_id}"; profile="${2:?profile}"; policy="${3:?policy}"
server_ip="${4:?server_ip}"; port="${5:?port}"; out="${6:?output_dir}"
deadline="${7:-300}"
binary="${TRACE_QUIC_CLIENT_BIN:-}"

[[ -x "$binary" ]] || {
  echo "TRACE_QUIC_CLIENT_BIN is not an executable patched QUIC client" >&2
  exit 78
}
mkdir -p "$out"
state_dir="/trace/testbed/state/$profile/$policy"
mkdir -p "$state_dir"

# Required patched-client contract.  The implementation must apply the named
# Initial policy and emit qlog plus TLS key material.  Do not replace this with
# a UDP generator: the evidence must come from a real QUIC/TLS connection.
exec "$binary" \
  --server "$server_ip" --port "$port" \
  --profile "$profile" --initial-policy "$policy" \
  --profile-csv /trace/testbed/dataset/measured_crypto_profiles.csv \
  --state-dir "$state_dir" \
  --deadline-ms "$deadline" \
  --qlog "$out/client.qlog" --keylog "$out/tls.keys" \
  --result-json "$out/client-result.json" \
  --run-id "$run_id"
