#!/usr/bin/env python3
"""Instrument ngtcp2's OpenSSL example client for the TRACE-FLIGHT testbed.

1. TF_CH_PAD=<n> adds an n-byte private-use extension (type 0xFFA5) to the
   ClientHello via SSL_CTX_add_custom_ext.  A larger ClientHello makes QUIC
   spread it over more Initial datagrams (each padded to >= 1200 bytes), and
   the server needs all of them before it can respond.  Servers ignore
   unknown extensions (RFC 8446, 4.2).
2. On handshake completion the client prints one line
     TF_RESULT handshake_ms=<ms> first_flight_bytes=<B> first_flight_dgrams=<n>
   and exits.  handshake_ms runs from the first datagram sent to TLS handshake
   completion, i.e. receipt and processing of the full server flight.
   first_flight_* count UDP payload sent before the first server datagram
   arrived (the anti-amplification credit the server could use).
"""
import sys

root = sys.argv[1]


def patch(path, pairs):
    s = open(path, encoding="utf-8").read()
    if "TRACE-FLIGHT" in s:
        print("already patched", path)
        return
    for old, new in pairs:
        assert s.count(old) == 1, (path, old[:60])
        s = s.replace(old, new)
    open(path, "w", encoding="utf-8").write(s)
    print("patched", path)


patch(f"{root}/examples/tls_client_context_ossl.cc", [
    ("""  if (SSL_CTX_set1_groups_list(ssl_ctx_, config.groups) != 1) {
    std::println(stderr, "SSL_CTX_set1_groups_list failed");
    return std::unexpected{Error::CRYPTO};
  }
""",
     """  if (SSL_CTX_set1_groups_list(ssl_ctx_, config.groups) != 1) {
    std::println(stderr, "SSL_CTX_set1_groups_list failed");
    return std::unexpected{Error::CRYPTO};
  }

  // TRACE-FLIGHT: optional ClientHello padding through a private-use
  // extension, which enlarges the client's Initial flight.
  if (const char *p = getenv("TF_CH_PAD"); p && atoi(p) > 0) {
    static std::vector<unsigned char> tf_pad;
    tf_pad.assign(static_cast<size_t>(atoi(p)), 0);
    if (SSL_CTX_add_custom_ext(
          ssl_ctx_, 0xffa5, SSL_EXT_CLIENT_HELLO,
          [](SSL *, unsigned int, unsigned int, const unsigned char **out,
             size_t *outlen, X509 *, size_t, int *, void *) -> int {
            *out = tf_pad.data();
            *outlen = tf_pad.size();
            return 1;
          },
          nullptr, nullptr, nullptr, nullptr) != 1) {
      std::println(stderr, "SSL_CTX_add_custom_ext failed");
      return std::unexpected{Error::CRYPTO};
    }
  }
"""),
    ("#include <cstring>", "#include <cstring>\n#include <cstdlib>\n#include <vector>"),
])

patch(f"{root}/examples/client.cc", [
    ("#include <cstring>\n", """#include <cstring>
#include <chrono>

// TRACE-FLIGHT instrumentation
namespace tf {
std::chrono::steady_clock::time_point t0;
bool started = false;
bool got_first = false;
size_t first_flight_bytes = 0;
size_t first_flight_dgrams = 0;
} // namespace tf
"""),
    ("""std::expected<void, Error> Client::handshake_completed() {
""", """std::expected<void, Error> Client::handshake_completed() {
  {
    auto ms = std::chrono::duration<double, std::milli>(
                std::chrono::steady_clock::now() - tf::t0)
                .count();
    std::println(stdout,
                 "TF_RESULT handshake_ms={:.3f} first_flight_bytes={} "
                 "first_flight_dgrams={}",
                 ms, tf::first_flight_bytes, tf::first_flight_dgrams);
    std::fflush(stdout);
    std::_Exit(0);
  }
"""),
    ("""  if (auto rv = ngtcp2_conn_read_pkt(conn_, &path, pi, data.data(), data.size(),""",
     """  tf::got_first = true;
  if (auto rv = ngtcp2_conn_read_pkt(conn_, &path, pi, data.data(), data.size(),"""),
    ("""                                             size_t gso_size) {
  assert(gso_size);

  if (debug::packet_lost(config.tx_loss_prob)) {""",
     """                                             size_t gso_size) {
  assert(gso_size);

  if (!tf::started) {
    tf::started = true;
    tf::t0 = std::chrono::steady_clock::now();
  }
  // Count each payload once: the no-GSO split below recurses per datagram.
  if (!tf::got_first && !(no_gso_ && data.size() > gso_size)) {
    tf::first_flight_bytes += data.size();
    tf::first_flight_dgrams += (data.size() + gso_size - 1) / gso_size;
  }

  if (debug::packet_lost(config.tx_loss_prob)) {"""),
])
