#!/usr/bin/env bash
set -euo pipefail

scenario_id="${1:?usage: apply_scenario.sh SCENARIO_ID SEED}"
seed="${2:?usage: apply_scenario.sh SCENARIO_ID SEED}"
csv=/trace/testbed/dataset/testbed_scenarios.csv

eval "$(python3 - "$csv" "$scenario_id" "$seed" <<'PY'
import csv, math, shlex, sys
path, wanted, seed = sys.argv[1:]
with open(path, newline='', encoding='utf-8') as f:
    row = next((r for r in csv.DictReader(f) if r['scenario_id'] == wanted), None)
if row is None:
    raise SystemExit(f'unknown scenario: {wanted}')
p = float(row['configured_loss_rate'])
directional = 1.0 - math.sqrt(max(0.0, 1.0 - p))
values = {
 'DELAY': row['configured_one_way_delay_ms'],
 'JITTER': str(float(row['configured_jitter_ms']) / 2.0),
 'LOSS_PERCENT': str(directional * 100.0),
 'CORRELATION': str(min(95.0, max(0.0, float(row['source_burst_parameter']) * 100.0)) if row['configured_loss_model'] != 'independent' else 0.0),
 'RATE': row['configured_bandwidth_mbps'],
 'QUEUE_BYTES': row['configured_queue_bytes'],
 'MTU': row['configured_mtu_bytes'],
 'SEED': seed,
}
for key, value in values.items():
    print(f'{key}={shlex.quote(value)}')
PY
)"

limit_packets=$(( (QUEUE_BYTES + MTU - 1) / MTU ))
(( limit_packets >= 2 )) || limit_packets=2

for address in 10.10.1.1 10.10.2.1; do
  iface="$(trace-iface-for-ip "$address")"
  [[ -n "$iface" ]] || { echo "interface for $address not found" >&2; exit 1; }
  tc qdisc del dev "$iface" root 2>/dev/null || true
  ip link set dev "$iface" mtu "$MTU"
  args=(qdisc replace dev "$iface" root netem
        limit "$limit_packets"
        delay "${DELAY}ms" "${JITTER}ms" distribution normal
        loss random "${LOSS_PERCENT}%")
  if python3 -c "raise SystemExit(0 if float('$CORRELATION') > 0 else 1)"; then
    args+=("${CORRELATION}%")
  fi
  args+=(rate "${RATE}mbit" seed "$SEED")
  tc "${args[@]}"
done

echo "applied scenario=$scenario_id seed=$seed mtu=$MTU directional_loss=${LOSS_PERCENT}%"
