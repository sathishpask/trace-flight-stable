#!/usr/bin/env bash
set -euo pipefail
for address in 10.10.1.1 10.10.2.1; do
  iface="$(trace-iface-for-ip "$address")"
  [[ -n "$iface" ]] || { echo "interface for $address not found" >&2; exit 1; }
  tc qdisc del dev "$iface" root 2>/dev/null || true
  ip link set dev "$iface" mtu 1500
done
