"""A pretend purifier talks to the hub over the same legacy TLS the real one uses."""
import asyncio
import ssl
import warnings

import pytest

from jelly_coway_core import hub as hub_module
from jelly_coway_core.hub import Hub, Unavailable
from jelly_coway_core.protocol import ProtocolError, decode, encode, receive, write_payload
from jelly_coway_core.tls import server_context

SERIAL = "ABCDEFGHIJ12345678"
MAC = "0008DC000001"
FIELD = b"F" * 16


def frame(payload):
    return encode(SERIAL, MAC, FIELD, payload)


def test_roundtrip_and_map():
    data = frame("A1010RM000200010001000300FF")
    decoded = decode(data)
    assert (decoded.serial, decoded.mac, decoded.code, decoded.flags) == (SERIAL, MAC, "A1010", "RM")
    assert decoded.attributes() == {"0001": 1, "0003": 255}
    assert write_payload("A1011", "0003", 2) == "A1011QG000100030002"


def test_bad_checksum_refused():
    data = bytearray(frame("A1012QG"))
    data[-3:-1] = b"00" if data[-3:-1] != b"00" else b"01"
    with pytest.raises(ProtocolError):
        decode(bytes(data))


def client_context():
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        context.minimum_version = context.maximum_version = ssl.TLSVersion.TLSv1
    context.set_ciphers("AES128-SHA:@SECLEVEL=0")
    return context


async def purifier(port, settings, accept_writes=True):
    """Connect, greet, answer queries and writes until cancelled."""
    reader, writer = await asyncio.open_connection("127.0.0.1", port, ssl=client_context())
    assert writer.get_extra_info("ssl_object").version() == "TLSv1"

    def pairs(values):
        return f"{len(values):04X}" + "".join(f"{k}{v:04X}" for k, v in values.items())

    writer.write(frame("A1000QMV0100"))
    assert (await receive(reader)).payload == b"A1000SG"
    writer.write(frame("A1020RM" + pairs({"0001": 7, "0011": 40})))
    try:
        while True:
            message = await receive(reader)
            if message.payload == b"A1012QG":
                writer.write(frame("A1012SM" + pairs(settings)))
            elif message.payload.startswith(b"A1011QG"):
                if accept_writes:
                    settings.update(message.attributes())
                writer.write(frame("A1011SM"))
            await writer.drain()
    finally:
        writer.close()


@pytest.mark.parametrize("accept", [True, False])
def test_conversation(tmp_path, accept):
    async def run():
        hub = Hub(server_context(tmp_path), 0, "127.0.0.1")
        await hub.start()
        seen = []
        hub.listen(seen.append)
        settings = {"0001": 1, "0002": 1, "0003": 1, "0007": 2}
        task = asyncio.create_task(purifier(hub.port, settings, accept))
        for _ in range(100):
            await asyncio.sleep(0.05)
            device = hub.devices.get(SERIAL)
            if device and device.settings and device.telemetry:
                break
        assert device.connected and device.mac == MAC
        assert device.settings["0003"] == 1 and device.telemetry == {"0001": 7, "0011": 40}
        if accept:
            await hub.write(SERIAL, "0003", 3)
            assert device.settings["0003"] == 3
        else:
            with pytest.raises(Unavailable):
                await hub.write(SERIAL, "0003", 3)
        assert SERIAL in seen
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        for _ in range(40):
            await asyncio.sleep(0.05)
            if not device.connected:
                break
        assert not device.connected
        with pytest.raises(Unavailable):
            await hub.write(SERIAL, "0003", 1)
        restored = Hub(None, 0, known=hub.snapshot())
        assert restored.devices[SERIAL].settings == device.settings
        await hub.stop()

    asyncio.run(run())


def test_certificate_is_sha1_and_valid(tmp_path):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding

    server_context(tmp_path)
    certificate = x509.load_pem_x509_certificate((tmp_path / "server-sha1.crt").read_bytes())
    assert certificate.signature_algorithm_oid.dotted_string == "1.2.840.113549.1.1.5"
    digest = hashes.Hash(hashes.SHA1())
    digest.update(certificate.tbs_certificate_bytes)
    from cryptography.hazmat.primitives.asymmetric import utils

    certificate.public_key().verify(
        certificate.signature, digest.finalize(), padding.PKCS1v15(), utils.Prehashed(hashes.SHA1())
    )
