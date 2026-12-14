"""The legacy TLS listener's certificate and context.

The purifier's Wi-Fi module only speaks TLS 1.0 with RSA and AES-SHA. That is
weak by today's standards: keep the port reachable from the purifier's own
network only, never from the internet.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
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
    try:  # the module is known to accept a SHA-1 certificate
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            signed = builder.sign(private, hashes.SHA1())
    except Exception:  # noqa: BLE001 - a build that refuses SHA-1 signing
        signed = builder.sign(private, hashes.SHA256())
    with open(key, "wb", opener=lambda p, f: os.open(p, f, 0o600)) as out:
        out.write(
            private.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.TraditionalOpenSSL,
                serialization.NoEncryption(),
            )
        )
    certificate.write_bytes(signed.public_bytes(serialization.Encoding.PEM))


def server_context(directory: Path) -> ssl.SSLContext:
    """Blocking: call it in an executor."""
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    certificate, key = directory / "server.crt", directory / "server.key"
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
