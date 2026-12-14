"""The legacy TLS listener's certificate and context.

The purifier's Wi-Fi module only speaks TLS 1.0 with RSA and AES-SHA. That is
weak by today's standards: keep the port reachable from the purifier's own
network only, never from the internet.
"""

from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta
import hashlib
import os
from pathlib import Path
import ssl
import warnings

CIPHERS = "AES256-SHA:AES128-SHA:@SECLEVEL=0"


def _create(certificate: Path, key: Path) -> None:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Coway_iTrust")])
    now = datetime.now(UTC)
    builder = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(private.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=3650))
    )
    # The module is known to accept a SHA-1 certificate; a SHA-256 one was not accepted by a 400S.
    # Current crypto libraries refuse to sign with SHA-1, so sign with SHA-256 for the layout,
    # then swap the algorithm and compute the SHA-1 signature directly.
    der = _resign_sha1(builder.sign(private, hashes.SHA256()), private)
    with open(key, "wb", opener=lambda p, f: os.open(p, f, 0o600)) as out:
        out.write(
            private.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.TraditionalOpenSSL,
                serialization.NoEncryption(),
            )
        )
    body = base64.encodebytes(der).decode("ascii")
    certificate.write_text(f"-----BEGIN CERTIFICATE-----\n{body}-----END CERTIFICATE-----\n")


def _der_length(size: int) -> bytes:
    if size < 128:
        return bytes([size])
    raw = size.to_bytes((size.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(raw)]) + raw


def _resign_sha1(signed, private) -> bytes:
    """The same certificate, signed sha1WithRSAEncryption (PKCS#1 v1.5)."""
    sha256_rsa = bytes.fromhex("06092a864886f70d01010b")
    sha1_rsa = bytes.fromhex("06092a864886f70d010105")
    tbs = signed.tbs_certificate_bytes
    if tbs.count(sha256_rsa) != 1:
        raise ValueError("unexpected certificate layout")
    tbs = tbs.replace(sha256_rsa, sha1_rsa)
    numbers = private.private_numbers()
    modulus = numbers.public_numbers.n
    size = (modulus.bit_length() + 7) // 8
    digest_info = bytes.fromhex("3021300906052b0e03021a05000414") + hashlib.sha1(tbs).digest()  # noqa: S324
    padded = b"\x00\x01" + b"\xff" * (size - 3 - len(digest_info)) + b"\x00" + digest_info
    signature = pow(int.from_bytes(padded, "big"), numbers.d, modulus).to_bytes(size, "big")
    algorithm = b"\x30\x0d" + sha1_rsa + b"\x05\x00"
    bits = b"\x03" + _der_length(size + 1) + b"\x00" + signature
    body = tbs + algorithm + bits
    return b"\x30" + _der_length(len(body)) + body


def server_context(directory: Path) -> ssl.SSLContext:
    """Blocking: call it in an executor."""
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    certificate, key = directory / "server-sha1.crt", directory / "server-sha1.key"
    if not (certificate.exists() and key.exists()):
        _create(certificate, key)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        context.minimum_version = ssl.TLSVersion.TLSv1
        context.maximum_version = ssl.TLSVersion.TLSv1
    context.set_ciphers(CIPHERS)
    context.load_cert_chain(certificate, key)
    return context
