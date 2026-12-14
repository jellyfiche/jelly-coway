"""The listener the purifiers connect to, and what each one last reported.

No Home Assistant imports here, so it can be tested on its own.

Conversation, as documented by shihanqu/coway-400s-local (MIT):
purifier  A1000QMV...      -> we answer A1000SG
we        A1012QG          -> purifier answers A1012SM + its settings
we        A1011QG + pair   -> purifier answers A1011SM (a setting was written)
purifier  A1010RM + map    -> we answer A1010SG (settings changed)
purifier  A1020RM + map    -> we answer A1020SG (measurements)
purifier  A1051RM + map    -> we answer A1051SG
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
import logging
import time

from .protocol import Frame, ProtocolError, encode, receive, write_payload

LOG = logging.getLogger(__name__)

FIRST_FRAME_TIMEOUT = 15
HANDSHAKE_TIMEOUT = 15
REPLY_TIMEOUT = 5
POLL_SECONDS = 300
MAX_CONNECTIONS = 8


class Unavailable(Exception):
    """The purifier is not connected or did not answer."""


@dataclass
class DeviceState:
    serial: str
    mac: str
    settings: dict[str, int] = field(default_factory=dict)  # A1010 / A1012
    telemetry: dict[str, int] = field(default_factory=dict)  # A1020
    other: dict[str, dict[str, int]] = field(default_factory=dict)  # any other code
    startup: str = ""  # the text after A1000QMV (firmware details)
    last_seen: float | None = None
    connected: bool = False
    peer: str | None = None


class _Connection:
    def __init__(self, writer: asyncio.StreamWriter, first: Frame) -> None:
        self.writer = writer
        self.first = first
        self.lock = asyncio.Lock()
        self.state_reply: asyncio.Future | None = None
        self.write_ack: asyncio.Event = asyncio.Event()

    async def send(self, payload: str) -> None:
        self.writer.write(encode(self.first.serial, self.first.mac, self.first.field, payload))
        await self.writer.drain()


class Hub:
    def __init__(self, ssl_context, port: int, host: str = "0.0.0.0", known: dict | None = None) -> None:
        self._ssl = ssl_context
        self._port = port
        self._host = host
        self._server: asyncio.Server | None = None
        self._tasks: set[asyncio.Task] = set()
        self._connections: dict[str, _Connection] = {}
        self._listeners: list[Callable[[str], None]] = []
        self.devices: dict[str, DeviceState] = {}
        for serial, saved in (known or {}).items():
            self.devices[serial] = DeviceState(
                serial,
                saved.get("mac", ""),
                dict(saved.get("settings", {})),
                dict(saved.get("telemetry", {})),
                {k: dict(v) for k, v in saved.get("other", {}).items()},
                saved.get("startup", ""),
            )

    # ---- lifecycle
    async def start(self) -> None:
        self._server = await asyncio.start_server(
            self._handle,
            self._host,
            self._port,
        )  # TLS starts inside _handle, so a failed handshake can be logged with its sender

    @property
    def port(self) -> int:
        return self._server.sockets[0].getsockname()[1] if self._server else self._port

    async def stop(self) -> None:
        if self._server:
            self._server.close()
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        if self._server:
            await self._server.wait_closed()
            self._server = None

    def listen(self, callback: Callable[[str], None]) -> Callable[[], None]:
        """Call back with a serial whenever that purifier's data changes."""
        self._listeners.append(callback)
        return lambda: self._listeners.remove(callback)

    def _notify(self, serial: str) -> None:
        for callback in list(self._listeners):
            try:
                callback(serial)
            except Exception:  # noqa: BLE001
                LOG.exception("A listener failed")

    def snapshot(self) -> dict:
        """What to keep across restarts."""
        return {
            serial: {
                "mac": d.mac,
                "settings": d.settings,
                "telemetry": d.telemetry,
                "other": d.other,
                "startup": d.startup,
            }
            for serial, d in self.devices.items()
        }

    # ---- one purifier's connection
    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        self._tasks.add(task)
        connection = None
        serial = None
        poller = None
        peer = (writer.get_extra_info("peername") or ("?",))[0]
        try:
            if len(self._tasks) > MAX_CONNECTIONS:
                return
            if self._ssl is not None:
                try:
                    await writer.start_tls(self._ssl, ssl_handshake_timeout=HANDSHAKE_TIMEOUT)
                except (OSError, TimeoutError) as err:  # ssl.SSLError is an OSError
                    LOG.warning("TLS handshake with %s failed: %s", peer, str(err) or type(err).__name__)
                    return
                LOG.debug("TLS handshake with %s done", peer)
            first = await asyncio.wait_for(receive(reader), timeout=FIRST_FRAME_TIMEOUT)
            if not first.payload.startswith(b"A1000Q"):
                raise ProtocolError("unexpected first message")
            serial = first.serial
            device = self.devices.get(serial)
            if device is None:
                device = self.devices[serial] = DeviceState(serial, first.mac)
            elif device.mac and device.mac != first.mac:
                raise ProtocolError("a known serial arrived with another MAC")
            device.mac = first.mac
            device.startup = first.payload[7:].decode("ascii", "replace")
            connection = _Connection(writer, first)
            old = self._connections.get(serial)
            if old:
                old.writer.close()
            self._connections[serial] = connection
            await connection.send("A1000SG")
            device.connected, device.peer, device.last_seen = True, peer, time.time()
            LOG.info("Purifier connected from %s", peer)
            self._notify(serial)
            poller = asyncio.create_task(self._poll(serial, connection))
            while True:
                frame = await receive(reader)
                if frame.serial != serial or frame.mac != first.mac:
                    raise ProtocolError("identity changed inside a connection")
                device.last_seen = time.time()
                await self._on_frame(device, connection, frame)
        except (asyncio.IncompleteReadError, ConnectionError):
            LOG.info("Purifier at %s disconnected", peer)
        except (OSError, ValueError, TimeoutError) as err:
            LOG.warning("Connection from %s closed: %s", peer, str(err) or type(err).__name__)
        finally:
            if poller:
                poller.cancel()
            if serial and self._connections.get(serial) is connection:
                del self._connections[serial]
                self.devices[serial].connected = False
                self._notify(serial)
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), 3)
            except (OSError, TimeoutError, asyncio.CancelledError):
                pass
            self._tasks.discard(task)

    async def _on_frame(self, device: DeviceState, connection: _Connection, frame: Frame) -> None:
        code, flags = frame.code, frame.flags
        attributes = frame.attributes()
        if code == "A1000" and flags.startswith("Q"):
            await connection.send("A1000SG")
            return
        if code == "A1012" and flags == "SM":
            if attributes is not None:
                device.settings.update(attributes)
            if connection.state_reply and not connection.state_reply.done():
                connection.state_reply.set_result(attributes)
        elif code == "A1011" and flags == "SM":
            connection.write_ack.set()
        elif flags == "RM":
            if attributes is not None:
                if code == "A1010":
                    device.settings.update(attributes)
                elif code == "A1020":
                    device.telemetry.update(attributes)
                else:
                    device.other.setdefault(code, {}).update(attributes)
            await connection.send(code + "SG")
        elif flags == "SM":
            connection.write_ack.set()  # the answer to a write under another code (A1051)
        else:
            LOG.debug("Unhandled message %s%s", code, flags)
        self._notify(device.serial)

    async def _poll(self, serial: str, connection: _Connection) -> None:
        while True:
            try:
                await self._query(connection)
            except (Unavailable, OSError):
                LOG.debug("State query got no answer")
            await asyncio.sleep(POLL_SECONDS)

    async def _query(self, connection: _Connection) -> dict | None:
        async with connection.lock:
            return await self._query_locked(connection)

    async def _query_locked(self, connection: _Connection) -> dict | None:
        connection.state_reply = asyncio.get_running_loop().create_future()
        await connection.send("A1012QG")
        try:
            return await asyncio.wait_for(connection.state_reply, REPLY_TIMEOUT)
        except TimeoutError as err:
            raise Unavailable("The purifier did not answer in time.") from err

    # ---- commands
    async def refresh(self, serial: str) -> None:
        connection = self._connections.get(serial)
        if connection is None:
            raise Unavailable("The purifier is not connected.")
        await self._query(connection)

    async def write(self, serial: str, key: str, value: int, code: str = "A1011") -> None:
        """Write one setting, wait for the purifier's answer, then read the settings back."""
        connection = self._connections.get(serial)
        if connection is None or connection.writer.is_closing():
            raise Unavailable("The purifier is not connected.")
        async with connection.lock:
            connection.write_ack.clear()
            try:
                await connection.send(write_payload(code, key, value))
                await asyncio.wait_for(connection.write_ack.wait(), REPLY_TIMEOUT)
            except TimeoutError as err:
                raise Unavailable("The purifier did not confirm the change.") from err
            except OSError as err:
                raise Unavailable("The connection to the purifier dropped.") from err
            if code == "A1011":
                await self._query_locked(connection)
                reported = self.devices[serial].settings.get(key)
                if reported != value:
                    raise Unavailable(
                        f"The purifier answered but still reports {reported} for setting {key}."
                    )
