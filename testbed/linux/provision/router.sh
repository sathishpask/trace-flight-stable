#!/usr/bin/env bash
set -euo pipefail
cat >/etc/sysctl.d/99-traceflight-router.conf <<'EOF'
net.ipv4.ip_forward=1
net.ipv4.conf.all.rp_filter=0
net.ipv4.conf.default.rp_filter=0
EOF
sysctl --system >/dev/null
cat >/etc/sudoers.d/traceflight-router <<'EOF'
vagrant ALL=(root) NOPASSWD: /sbin/tc, /usr/sbin/ip, /trace/testbed/linux/router/apply_scenario.sh, /trace/testbed/linux/router/clear_scenario.sh
EOF
chmod 0440 /etc/sudoers.d/traceflight-router
