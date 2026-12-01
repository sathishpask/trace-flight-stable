#!/bin/bash
# Patch and (re)build ngtcp2 with the OpenSSL backend and its example
# programs (osslclient / osslserver), which need nghttp3 and libev.
set -euo pipefail
command -v g++-14 >/dev/null || { sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q g++-14 >/dev/null; }
P=$HOME/pq
cd $P/src/ngtcp2
git checkout -q -- examples
git submodule update -q --init || { rm -rf third-party/urlparse tests/munit .git/modules; git submodule update -q --init; }
python3 $HOME/patch_ngtcp2.py "$PWD"
./configure -q CC=gcc-14 CXX=g++-14 PKG_CONFIG_PATH=$P/ossl/lib/pkgconfig:$P/nghttp3/lib/pkgconfig \
  LDFLAGS="-Wl,-rpath,$P/ossl/lib -Wl,-rpath,$P/nghttp3/lib" \
  --with-openssl --with-libnghttp3 --with-libev > configure.out 2>&1 || { tail -30 configure.out; exit 1; }
grep -E "OpenSSL|libnghttp3|libev|Examples" configure.out | head || true
make -j"$(nproc)" > make.out 2>&1 || { grep -m5 -E "error" make.out; exit 1; }
ls -l examples/osslclient examples/osslserver
echo "ngtcp2-patched $(git rev-parse HEAD) +patch_ngtcp2.py" >> $P/software_lock.txt
