#!/bin/bash
# Build OpenSSL 3.5 (native ML-KEM / ML-DSA, QUIC TLS API), nghttp3 and
# ngtcp2 with the OpenSSL crypto backend.  Records exact commits.
set -euo pipefail
P=$HOME/pq
mkdir -p $P/src && cd $P/src
log() { echo "[$(date -u +%H:%M:%S)] $*"; }

if [ ! -x $P/ossl/bin/openssl ]; then
  log "openssl"
  git clone -q --depth 1 -b openssl-3.5.9 https://github.com/openssl/openssl.git \
    || git clone -q --depth 1 -b openssl-3.5 https://github.com/openssl/openssl.git
  cd openssl
  ./config --prefix=$P/ossl --libdir=lib no-docs -Wl,-rpath,$P/ossl/lib > /dev/null
  make -j"$(nproc)" > /dev/null
  make install_sw > /dev/null
  cd ..
fi

if [ ! -f $P/nghttp3/lib/libnghttp3.so ]; then
  log "nghttp3"
  git clone -q --depth 1 --recursive https://github.com/ngtcp2/nghttp3.git
  cd nghttp3 && autoreconf -i > /dev/null 2>&1
  ./configure -q --prefix=$P/nghttp3 --enable-lib-only > /dev/null
  make -j"$(nproc)" > /dev/null && make install > /dev/null
  cd ..
fi

if [ ! -d ngtcp2 ]; then
  log "ngtcp2 clone"
  git clone -q --depth 1 https://github.com/ngtcp2/ngtcp2.git
fi
log "ngtcp2 build"
cd ngtcp2
[ -f configure ] || autoreconf -i > /dev/null 2>&1
./configure -q PKG_CONFIG_PATH=$P/ossl/lib/pkgconfig:$P/nghttp3/lib/pkgconfig \
  LDFLAGS="-Wl,-rpath,$P/ossl/lib -Wl,-rpath,$P/nghttp3/lib" \
  --with-openssl --without-gnutls --without-boringssl --without-picotls \
  --without-wolfssl --without-libnghttp3 2>/dev/null || \
./configure -q PKG_CONFIG_PATH=$P/ossl/lib/pkgconfig:$P/nghttp3/lib/pkgconfig \
  LDFLAGS="-Wl,-rpath,$P/ossl/lib -Wl,-rpath,$P/nghttp3/lib" --with-openssl > /dev/null
make -j"$(nproc)" > /dev/null
cd ..

{
  echo "openssl $(cd openssl && git rev-parse HEAD) $($P/ossl/bin/openssl version)"
  echo "nghttp3 $(cd nghttp3 && git rev-parse HEAD)"
  echo "ngtcp2 $(cd ngtcp2 && git rev-parse HEAD)"
} > $P/software_lock.txt
ls ngtcp2/examples | grep -E "^(ossl|qtls)?(client|server)$|client$|server$" || true
log "done"
