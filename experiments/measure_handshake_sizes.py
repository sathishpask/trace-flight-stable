# -*- coding: utf-8 -*-
"""Measure real TLS 1.3 handshake message sizes with post-quantum algorithms.

Builds three-level certificate chains (root -> intermediate -> leaf) with
OpenSSL 3.5, runs local ``openssl s_server`` / ``s_client`` handshakes with
the requested key-exchange group, and records the length of every handshake
message from the ``-msg`` trace.  Lengths include the 4-byte handshake header,
which is what QUIC carries in CRYPTO frames.

Each configuration is measured with and without RFC 8879 certificate
compression (zlib, the algorithm this OpenSSL build supports).  Brotli and
zstd ratios are computed offline on the same Certificate message bytes when
the Python modules are available.

Differences from QUIC, recorded in the output and stated in the paper:
  * The handshake runs over TCP.  Middlebox-compatibility mode is disabled
    (``-no_middlebox``), so legacy_session_id is empty as in QUIC.
  * QUIC adds the quic_transport_parameters extension to ClientHello and
    EncryptedExtensions; it is not present here and is added as a stated
    allowance by the consumer of this file.

    python -m experiments.measure_handshake_sizes
"""

import csv
import hashlib
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import zlib

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_CSV = os.path.join(BASE_DIR, "results", "measured_tls13_handshake_sizes.csv")
CHAIN_DIR = os.path.join(os.path.dirname(BASE_DIR), "testbed", "pki")
OPENSSL = shutil.which("openssl") or "openssl"
SERVER_NAME = "server.trace-flight.test"

# (config_id, description, kem_group, signature algorithm for the whole chain)
CONFIGS = [
    ("M0", "Classical: X25519, ECDSA P-256 chain", "X25519", "EC-P256"),
    ("M0b", "Classical: P-256 ECDHE, ECDSA P-256 chain", "P-256", "EC-P256"),
    ("M1", "Hybrid KEM, classical chain: X25519MLKEM768, ECDSA P-256", "X25519MLKEM768", "EC-P256"),
    ("M1b", "Hybrid KEM, classical chain: SecP256r1MLKEM768, ECDSA P-256", "SecP256r1MLKEM768", "EC-P256"),
    ("M2", "Hybrid KEM, PQ chain: SecP256r1MLKEM768, ML-DSA-44", "SecP256r1MLKEM768", "ML-DSA-44"),
    ("M3", "PQ: ML-KEM-768, ML-DSA-44 chain", "MLKEM768", "ML-DSA-44"),
    ("M4", "PQ: ML-KEM-1024, ML-DSA-65 chain", "MLKEM1024", "ML-DSA-65"),
    ("M5", "PQ: ML-KEM-1024, ML-DSA-87 chain", "MLKEM1024", "ML-DSA-87"),
]
MESSAGES = ["ClientHello", "ServerHello", "EncryptedExtensions", "Certificate",
            "CompressedCertificate", "CertificateVerify", "Finished"]


def run(args, **kw):
    return subprocess.run(args, check=True, capture_output=True, text=True, **kw)


def genkey(alg, path):
    if alg == "EC-P256":
        run([OPENSSL, "genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256", "-out", path])
    else:
        run([OPENSSL, "genpkey", "-algorithm", alg, "-out", path])


def write_ext(path, text):
    with open(path, "w", encoding="ascii") as f:
        f.write(text)


def build_chain(alg):
    """Root -> intermediate -> leaf, with WebPKI-like extensions."""
    d = os.path.join(CHAIN_DIR, alg)
    if os.path.exists(os.path.join(d, "leaf.pem")):
        return d
    os.makedirs(d, exist_ok=True)
    j = lambda n: os.path.join(d, n)
    for n in ("root", "int", "leaf"):
        genkey(alg, j(f"{n}.key"))
    write_ext(j("root.ext"), "basicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign,cRLSign\n"
                             "subjectKeyIdentifier=hash\n")
    run([OPENSSL, "req", "-x509", "-new", "-key", j("root.key"), "-days", "3650",
         "-subj", "/C=US/O=TRACE-FLIGHT Test PKI/CN=TRACE-FLIGHT Test Root CA",
         "-extensions", "v3", "-config", _req_config(j("root.ext"), d), "-out", j("root.pem")])
    run([OPENSSL, "req", "-new", "-key", j("int.key"),
         "-subj", "/C=US/O=TRACE-FLIGHT Test PKI/CN=TRACE-FLIGHT Test Issuing CA 1", "-out", j("int.csr")])
    write_ext(j("int.ext"), "basicConstraints=critical,CA:TRUE,pathlen:0\nkeyUsage=critical,digitalSignature,keyCertSign,cRLSign\n"
                            "extendedKeyUsage=serverAuth,clientAuth\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid:always\n"
                            "certificatePolicies=2.23.140.1.2.1\n"
                            "authorityInfoAccess=caIssuers;URI:http://pki.trace-flight.test/root.crt\n"
                            "crlDistributionPoints=URI:http://pki.trace-flight.test/root.crl\n")
    run([OPENSSL, "x509", "-req", "-in", j("int.csr"), "-CA", j("root.pem"), "-CAkey", j("root.key"),
         "-CAcreateserial", "-days", "1825", "-extfile", j("int.ext"), "-out", j("int.pem")])
    run([OPENSSL, "req", "-new", "-key", j("leaf.key"), "-subj", f"/CN={SERVER_NAME}", "-out", j("leaf.csr")])
    write_ext(j("leaf.ext"), "basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\n"
                             "extendedKeyUsage=serverAuth\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid:always\n"
                             f"subjectAltName=DNS:{SERVER_NAME},DNS:www.trace-flight.test\n"
                             "certificatePolicies=2.23.140.1.2.1\n"
                             "authorityInfoAccess=OCSP;URI:http://ocsp.trace-flight.test,caIssuers;URI:http://pki.trace-flight.test/int.crt\n")
    run([OPENSSL, "x509", "-req", "-in", j("leaf.csr"), "-CA", j("int.pem"), "-CAkey", j("int.key"),
         "-CAcreateserial", "-days", "90", "-extfile", j("leaf.ext"), "-out", j("leaf.pem")])
    return d


def _req_config(ext_path, d):
    cfg = os.path.join(d, "req.cnf")
    with open(ext_path, encoding="ascii") as f:
        ext = f.read()
    write_ext(cfg, "[req]\ndistinguished_name=dn\n[dn]\n[v3]\n" + ext)
    return cfg


def der_len(pem_path):
    out = subprocess.run([OPENSSL, "x509", "-in", pem_path, "-outform", "DER"], check=True, capture_output=True)
    return len(out.stdout), out.stdout


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


MSG_RE = re.compile(r"^(<<<|>>>)\s+TLS 1\.3,\s+Handshake\s+\[length\s+([0-9a-fA-F]+)\],\s+(\w+)", re.M)


def handshake(chain_dir, group, compress):
    port = free_port()
    j = lambda n: os.path.join(chain_dir, n)
    # -www: the server answers without reading its own stdin (which would EOF).
    srv_cmd = [OPENSSL, "s_server", "-www", "-accept", f"127.0.0.1:{port}", "-naccept", "1", "-quiet",
               "-tls1_3", "-no_middlebox", "-groups", group, "-alpn", "h3",
               "-cert", j("leaf.pem"), "-key", j("leaf.key"), "-cert_chain", j("int.pem")]
    if compress:
        srv_cmd.append("-cert_comp")
    else:
        srv_cmd.append("-no_tx_cert_comp")
    srv = subprocess.Popen(srv_cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
    try:
        time.sleep(1.0)  # no probe connection: it would consume -naccept 1
        cli_cmd = [OPENSSL, "s_client", "-connect", f"127.0.0.1:{port}", "-tls1_3", "-no_middlebox",
                   "-groups", group, "-alpn", "h3", "-servername", SERVER_NAME,
                   "-CAfile", j("root.pem"), "-verify_return_error", "-msg"]
        if not compress:
            cli_cmd.append("-no_rx_cert_comp")
        # Windows s_client does not see stdin EOF; "Q" at line start makes it quit.
        cli = subprocess.run(cli_cmd, input="Q" + chr(10), capture_output=True, text=True, timeout=30)
    finally:
        srv.kill()
        srv.wait()
    text = cli.stdout + cli.stderr
    if "Verify return code: 0 (ok)" not in text:
        raise RuntimeError(f"handshake/verification failed for {group}:\n{text[-1500:]}")
    sizes = {}
    for direction, hexlen, name in MSG_RE.findall(text):
        # first occurrence only (ignore post-handshake NewSessionTicket etc.)
        sizes.setdefault(name, int(hexlen, 16))
    neg_group = re.search(r"(?:Negotiated TLS1\.3 group|Server Temp Key|Peer Temp Key):\s*([^\r\n,]+)", text)
    sig = re.search(r"Peer signature type:\s*([^\r\n]+)", text)
    return sizes, (neg_group.group(1).strip() if neg_group else ""), (sig.group(1).strip() if sig else "")


def offline_compression(cert_msg_body):
    out = {"zlib_offline": len(zlib.compress(cert_msg_body, 9))}
    try:
        import brotli  # type: ignore
        out["brotli_offline"] = len(brotli.compress(cert_msg_body, quality=11))
    except ImportError:
        out["brotli_offline"] = ""
    try:
        import zstandard  # type: ignore
        out["zstd_offline"] = len(zstandard.ZstdCompressor(level=19).compress(cert_msg_body))
    except ImportError:
        out["zstd_offline"] = ""
    return out


def main():
    os.makedirs(os.path.dirname(OUT_CSV), exist_ok=True)
    ver = run([OPENSSL, "version"]).stdout.strip()
    rows = []
    for cid, desc, group, alg in CONFIGS:
        d = build_chain(alg)
        leaf_len, leaf_der = der_len(os.path.join(d, "leaf.pem"))
        int_len, int_der = der_len(os.path.join(d, "int.pem"))
        chain_sha = hashlib.sha256(leaf_der + int_der).hexdigest()
        plain, neg, sig = handshake(d, group, compress=False)
        comp, _, _ = handshake(d, group, compress=True)
        # Certificate message body as sent: context(1) + list len(3) + per-cert len(3)+der+ext len(2)
        cert_body = b"\x00" + (len(leaf_der) + len(int_der) + 10).to_bytes(3, "big")
        for der in (leaf_der, int_der):
            cert_body += len(der).to_bytes(3, "big") + der + b"\x00\x00"
        off = offline_compression(cert_body)
        server_flight = sum(plain.get(m, 0) for m in
                            ("ServerHello", "EncryptedExtensions", "Certificate", "CertificateVerify", "Finished"))
        server_flight_comp = sum(comp.get(m, 0) for m in
                                 ("ServerHello", "EncryptedExtensions", "CompressedCertificate",
                                  "Certificate", "CertificateVerify", "Finished"))
        row = {
            "config_id": cid, "description": desc, "kem_group": group, "negotiated_group": neg,
            "chain_signature_algorithm": alg, "peer_signature_type": sig,
            "leaf_der_bytes": leaf_len, "intermediate_der_bytes": int_len, "chain_sha256": chain_sha,
            "client_hello_bytes": plain.get("ClientHello", ""),
            "server_hello_bytes": plain.get("ServerHello", ""),
            "encrypted_extensions_bytes": plain.get("EncryptedExtensions", ""),
            "certificate_bytes": plain.get("Certificate", ""),
            "certificate_verify_bytes": plain.get("CertificateVerify", ""),
            "finished_bytes": plain.get("Finished", ""),
            "server_flight_bytes": server_flight,
            "compressed_certificate_bytes_zlib": comp.get("CompressedCertificate", ""),
            "server_flight_bytes_zlib": server_flight_comp,
            "certificate_body_bytes_offline": len(cert_body),
            **{f"certificate_{k}_bytes": v for k, v in off.items()},
            "source_type": "openssl_tls13_local_measured",
            "openssl_version": ver,
            "transport": "TCP (TLS 1.3, middlebox compat off); QUIC transport parameters not included",
        }
        rows.append(row)
        print(f"{cid:4s} {group:18s} {alg:9s} CH={row['client_hello_bytes']:>5} "
              f"flight={server_flight:>6} flight_zlib={server_flight_comp:>6} cert={row['certificate_bytes']}",
              flush=True)
    with open(OUT_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"[SUCCESS] {OUT_CSV}")


if __name__ == "__main__":
    main()
