#!/bin/bash
# Start one ngtcp2 OpenSSL server per measured configuration.
#   port  config  group            certificate chain
#   4433  M3L     MLKEM768         ML-DSA-44 leaf only (no intermediate)
#   4434  M1      X25519MLKEM768   ECDSA P-256
#   4435  M3      MLKEM768         ML-DSA-44
#   4436  M4      MLKEM1024        ML-DSA-65
# Chains are leaf + intermediate (fullchain.pem), as a web server sends them.
set -e
S=$HOME/pq/src/ngtcp2/examples/osslserver
PKI=$HOME/pki
pkill -f osslserver 2>/dev/null || true
sleep 0.5
start() {
  port=$1; group=$2; alg=$3
  cat $PKI/$alg/leaf.pem $PKI/$alg/int.pem > $PKI/$alg/fullchain.pem
  nohup $S -q --groups "$group" 0.0.0.0 "$port" $PKI/$alg/leaf.key $PKI/$alg/fullchain.pem \
    > $HOME/server_$port.log 2>&1 &
}
# leaf-only chain for M3L
cp $PKI/ML-DSA-44/leaf.pem $PKI/ML-DSA-44/leafonly.pem
nohup $S -q --groups MLKEM768 0.0.0.0 4433 $PKI/ML-DSA-44/leaf.key $PKI/ML-DSA-44/leafonly.pem   > $HOME/server_4433.log 2>&1 &
start 4434 X25519MLKEM768 EC-P256
start 4435 MLKEM768 ML-DSA-44
start 4436 MLKEM1024 ML-DSA-65
sleep 1
pgrep -a osslserver
