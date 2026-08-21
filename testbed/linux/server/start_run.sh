#!/usr/bin/env bash
set -euo pipefail
run_id="${1:?run_id}"; profile="${2:?profile}"; policy="${3:?policy}"; port="${4:-4433}"
out="/trace/testbed/raw/$run_id"
mkdir -p "$out"
config=/trace/testbed/linux/config.env
[[ -f "$config" ]] || { echo "config.env missing" >&2; exit 2; }
# shellcheck disable=SC1090
source "$config"
if [[ -f /var/lib/traceflight/server.pid ]]; then
  sudo kill "$(cat /var/lib/traceflight/server.pid)" 2>/dev/null || true
fi
sudo pkill -f "tcpdump.*$port" 2>/dev/null || true
iface="$(trace-iface-for-ip 10.10.2.2)"
sudo tcpdump -U -i "$iface" -s 0 -w "$out/server.pcap" "udp port $port" \
  >"$out/server-tcpdump.stdout" 2>"$out/server-tcpdump.stderr" &
echo $! >"$out/server-tcpdump.pid"
nohup /trace/testbed/linux/adapters/server_adapter.sh \
  "$run_id" "$profile" "$policy" 10.10.2.2 "$port" "$out" \
  >"$out/server.stdout" 2>"$out/server.stderr" &
echo $! >"$out/server.pid"
cp "$out/server.pid" /var/lib/traceflight/server.pid
sleep 0.3
kill -0 "$(cat "$out/server.pid")" 2>/dev/null || {
  echo "server failed to start" >&2
  cat "$out/server.stderr" >&2 || true
  exit 1
}
