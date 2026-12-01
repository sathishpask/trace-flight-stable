#!/bin/bash
# Usage: sudo ./netem.sh <server_ip> <rtt_ms> <loss_pct>   |  sudo ./netem.sh clear
# Emulates a path on the CLIENT only, for traffic to/from <server_ip>:
# half the RTT and the loss rate are applied on egress, half on ingress (ifb0).
# Other traffic (SSH) is untouched.
set -e
DEV=$(ip -o -4 route show to default | awk '{print $5}' | head -1)
clear_all() {
  tc qdisc del dev "$DEV" root 2>/dev/null || true
  tc qdisc del dev "$DEV" ingress 2>/dev/null || true
  tc qdisc del dev ifb0 root 2>/dev/null || true
}
if [ "$1" = "clear" ]; then clear_all; exit 0; fi
SERVER=$1; RTT=$2; LOSS=$3
HALF=$(awk "BEGIN{printf \"%.1f\", $RTT/2}")
clear_all
modprobe ifb numifbs=1 2>/dev/null || true
ip link set dev ifb0 up
# egress: prio band 3 gets netem; only packets to the server are classified into it
tc qdisc add dev "$DEV" root handle 1: prio bands 3 priomap 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1
tc qdisc add dev "$DEV" parent 1:3 handle 30: netem delay "${HALF}ms" loss "${LOSS}%" limit 100000
tc filter add dev "$DEV" parent 1: protocol ip prio 1 u32 match ip dst "$SERVER"/32 flowid 1:3
# ingress: redirect packets from the server to ifb0, which applies the other half
tc qdisc add dev "$DEV" handle ffff: ingress
tc filter add dev "$DEV" parent ffff: protocol ip prio 1 u32 match ip src "$SERVER"/32 \
  action mirred egress redirect dev ifb0
tc qdisc add dev ifb0 root netem delay "${HALF}ms" loss "${LOSS}%" limit 100000
