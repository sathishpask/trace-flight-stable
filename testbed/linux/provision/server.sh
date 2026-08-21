#!/usr/bin/env bash
set -euo pipefail
ip route replace 10.10.1.0/24 via 10.10.2.1
cat >/etc/sudoers.d/traceflight-server <<'EOF'
vagrant ALL=(root) NOPASSWD: /usr/sbin/tcpdump, /usr/bin/pkill
EOF
chmod 0440 /etc/sudoers.d/traceflight-server
