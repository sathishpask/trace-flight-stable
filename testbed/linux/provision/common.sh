#!/usr/bin/env bash
set -euo pipefail

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends \
  build-essential ca-certificates cmake git jq pkg-config python3 python3-venv \
  tcpdump tshark iproute2 ethtool chrony rsync curl openssl

install -d -o vagrant -g vagrant /var/lib/traceflight /var/log/traceflight
install -d -o vagrant -g vagrant /trace/testbed/raw

cat >/etc/sysctl.d/99-traceflight.conf <<'EOF'
net.core.rmem_max=16777216
net.core.wmem_max=16777216
EOF
sysctl --system >/dev/null

systemctl enable --now chrony

find /trace/testbed/linux -type f -name '*.sh' -exec chmod 0755 {} +
find /trace/testbed/linux -type f -name '*.py' -exec chmod 0755 {} +

cat >/usr/local/bin/trace-iface-for-ip <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
ip -o -4 addr show | awk -v target="$1" '$4 ~ ("^" target "/") {print $2; exit}'
EOF
chmod 0755 /usr/local/bin/trace-iface-for-ip
