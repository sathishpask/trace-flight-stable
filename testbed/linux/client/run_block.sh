#!/usr/bin/env bash
set -euo pipefail

block="${1:?usage: run_block.sh BLOCK_ID [MAX_RUNS]}"
max_runs="${2:-0}"
root=/trace
manifest="$root/testbed/dataset/run_manifest.csv"
config="$root/testbed/linux/config.env"
[[ -f "$config" ]] || { echo "copy config.env.example to config.env" >&2; exit 2; }
# shellcheck disable=SC1090
source "$config"

provider="${TRACE_VAGRANT_PROVIDER:-virtualbox}"
router_key="/vagrant/.vagrant/machines/router/$provider/private_key"
server_key="/vagrant/.vagrant/machines/server/$provider/private_key"
ssh_opts=(-o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null)
ssh_router=(ssh "${ssh_opts[@]}" -i "$router_key" vagrant@10.10.1.1)
ssh_server=(ssh "${ssh_opts[@]}" -i "$server_key" vagrant@10.10.2.2)

mapfile -t runs < <(python3 - "$manifest" "$root/testbed/dataset/measured_connections.csv" "$block" <<'PY'
import csv, sys
completed=set()
with open(sys.argv[2], newline='', encoding='utf-8') as f:
    completed={row['run_id'] for row in csv.DictReader(f) if row.get('run_id')}
with open(sys.argv[1], newline='', encoding='utf-8') as f:
    for row in csv.DictReader(f):
        if row['block_id'] == sys.argv[3] and row['run_id'] not in completed:
            print('\t'.join(row[k] for k in ('run_id','scenario_id','profile_id','mechanism_policy','testbed_seed','deadline_ms')))
PY
)
if (( ${#runs[@]} == 0 )); then
  echo "No unattempted runs remain in $block"
  exit 0
fi
(( max_runs == 0 || max_runs <= ${#runs[@]} )) || max_runs=${#runs[@]}
(( max_runs == 0 )) && max_runs=${#runs[@]}

for ((index=0; index<max_runs; index++)); do
  IFS=$'\t' read -r run_id scenario profile policy seed deadline <<<"${runs[$index]}"
  out="$root/testbed/raw/$run_id"
  mkdir -p "$out"
  started="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  status=captured_unparsed
  reason=""

  if ! "${ssh_router[@]}" sudo /trace/testbed/linux/router/apply_scenario.sh "$scenario" "$seed" \
      >"$out/router.stdout" 2>"$out/router.stderr"; then
    status=failed; reason=router_configuration_failed
  elif ! "${ssh_server[@]}" /trace/testbed/linux/server/start_run.sh "$run_id" "$profile" "$policy" "${TRACE_SERVER_PORT:-4433}"; then
    status=failed; reason=server_start_failed
  else
    iface="$(trace-iface-for-ip 10.10.1.2)"
    sudo tcpdump -U -i "$iface" -s 0 -w "$out/client.pcap" "udp port ${TRACE_SERVER_PORT:-4433}" \
      >"$out/client-tcpdump.stdout" 2>"$out/client-tcpdump.stderr" &
    capture_pid=$!
    set +e
    timeout "$(( (deadline + 999) / 1000 + 10 ))" \
      "$root/testbed/linux/adapters/client_adapter.sh" "$run_id" "$profile" "$policy" \
      "${TRACE_SERVER_IP:-10.10.2.2}" "${TRACE_SERVER_PORT:-4433}" "$out" "$deadline" \
      >"$out/client.stdout" 2>"$out/client.stderr"
    client_rc=$?
    set -e
    sudo kill "$capture_pid" 2>/dev/null || true
    "${ssh_server[@]}" /trace/testbed/linux/server/stop_run.sh "$run_id" || true
    if (( client_rc != 0 )); then
      status=failed; reason="client_exit_$client_rc"
    elif [[ ! -s "$out/client.pcap" || ! -s "$out/client.qlog" ]]; then
      status=failed; reason=required_evidence_missing
    fi
  fi

  python3 - "$out/run-record.json" "$run_id" "$started" "$status" "$reason" <<'PY'
import json, os, sys
path, run_id, started, status, reason = sys.argv[1:]
base = os.path.relpath(os.path.dirname(path), '/trace')
data = {'run_id': run_id, 'started_utc': started, 'status': status,
        'failure_reason': reason,
        'qlog_path': f'{base}/client.qlog', 'pcap_path': f'{base}/client.pcap',
        'keylog_path': f'{base}/tls.keys', 'stdout_log_path': f'{base}/client.stdout',
        'stderr_log_path': f'{base}/client.stderr'}
with open(path, 'w', encoding='utf-8') as f: json.dump(data, f, indent=2)
PY
  python3 "$root/testbed/linux/client/record_result.py" "$root" "$out/run-record.json"
  echo "[$((index+1))/$max_runs] $run_id $status $reason"
done
