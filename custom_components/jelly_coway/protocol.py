"""Wire format of the Airmega 400S (AP-2015E, WIZnet Wi-Fi module).

Frame: STX | "0101" | serial[18] | MAC[12 hex] | field[16] | length[4 hex] |
payload | checksum[2 hex] | ETX. length = len(payload) + 3; the checksum is
the sum of every byte before it, modulo 256. A payload starts with a message
code (A1010 ...) and two flag letters, and may carry a map: a 4-hex count,
then pairs of 4-hex key and 4-hex value.

The format was documented by shihanqu/coway-400s-local (MIT).
"""

from __future__ import annotations

from dataclasses import dataclass
import re

HEADER = b"\x020101"
MAX_PAYLOAD = 4096
SERIAL = re.compile(r"[A-Z0-9]{18}")
MAC = re.compile(r"[0-9A-F]{12}")


class ProtocolError(ValueError):
    """A frame that does not follow the format."""


@dataclass(frozen=True)
class Frame:
    serial: str
    mac: str
    field: bytes
    payload: bytes

    @property
    def code(self) -> str:
        return self.payload[:5].decode("ascii", "replace")

    @property
    def flags(self) -> str:
        return self.payload[5:7].decode("ascii", "replace")

    def attributes(self) -> dict[str, int] | None:
        """The key/value map after the flags, or None when there is none."""
        body = self.payload[7:]
        if len(body) < 4:
            return None
        try:
            count = int(body[:4], 16)
            if len(body) != 4 + count * 8:
                return None
            return {
                body[i : i + 4].decode("ascii").upper(): int(body[i + 4 : i + 8], 16)
                for i in range(4, len(body), 8)
            }
        except (ValueError, UnicodeError):
            return None


def encode(serial: str, mac: str, field: bytes, payload: str | bytes) -> bytes:
    body = payload.encode("ascii") if isinstance(payload, str) else payload
    if not SERIAL.fullmatch(serial) or not MAC.fullmatch(mac):
        raise ProtocolError("invalid serial or MAC")
    if len(field) != 16 or not 7 <= len(body) <= MAX_PAYLOAD:
        raise ProtocolError("invalid field length")
    prefix = HEADER + serial.encode() + mac.encode() + field + f"{len(body) + 3:04X}".encode() + body
    return prefix + f"{sum(prefix) & 255:02X}".encode() + b"\x03"


def decode(data: bytes) -> Frame:
    if len(data) < 65 or data[:5] != HEADER or data[-1:] != b"\x03":
        raise ProtocolError("invalid frame markers")
    try:
        serial = data[5:23].decode("ascii")
        mac = data[23:35].decode("ascii")
        declared = int(data[51:55], 16)
        checksum = int(data[-3:-1], 16)
    except (ValueError, UnicodeError) as err:
        raise ProtocolError("invalid header") from err
    if not SERIAL.fullmatch(serial) or not MAC.fullmatch(mac):
        raise ProtocolError("invalid serial or MAC")
    if declared != len(data) - 55:
        raise ProtocolError("invalid declared length")
    if checksum != sum(data[:-3]) & 255:
        raise ProtocolError("invalid checksum")
    return Frame(serial, mac, data[35:51], data[55:-3])


async def receive(reader) -> Frame:
    prefix = await reader.readexactly(55)
    if prefix[:5] != HEADER:
        raise ProtocolError("invalid frame marker")
    try:
        size = int(prefix[51:55], 16)
    except ValueError as err:
        raise ProtocolError("invalid length field") from err
    if not 10 <= size <= MAX_PAYLOAD + 3:
        raise ProtocolError("frame too long")
    return decode(prefix + await reader.readexactly(size))


def write_payload(code: str, key: str, value: int) -> str:
    """A one-pair write, e.g. A1011QG 0001 0003 0002 for speed 2."""
    if not re.fullmatch(r"A1[0-9]{3}", code) or not re.fullmatch(r"[0-9A-F]{4}", key):
        raise ProtocolError("invalid code or key")
    if not 0 <= value <= 0xFFFF:
        raise ProtocolError("value out of range")
    return f"{code}QG0001{key}{value:04X}"
