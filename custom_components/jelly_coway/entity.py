"""What every entity of a purifier shares."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo, format_mac
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .hub import DeviceState, Hub, Unavailable


def setup_platform(entry, async_add_entities, candidates: Callable[[Hub, str], Iterable]) -> None:
    """Add a purifier's entities when it is first seen, and later ones as it reports more.

    candidates yields (key, wanted, constructor) for one purifier.
    """
    hub: Hub = entry.runtime_data.hub
    created: set[tuple[str, str]] = set()

    @callback
    def check(serial: str) -> None:
        new = []
        for key, wanted, make in candidates(hub, serial):
            if wanted and (serial, key) not in created:
                created.add((serial, key))
                new.append(make())
        if new:
            async_add_entities(new)

    for serial in list(hub.devices):
        check(serial)
    entry.async_on_unload(hub.listen(check))


class CowayEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, hub: Hub, serial: str, key: str) -> None:
        self.hub = hub
        self.serial = serial
        self._attr_unique_id = f"{serial}_{key}"
        self._attr_translation_key = key
        device = hub.devices[serial]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, serial)},
            connections={(CONNECTION_NETWORK_MAC, format_mac(device.mac))} if device.mac else set(),
            manufacturer="Coway",
            model="Airmega 400S",
            model_id="AP-2015E",
            name="Airmega 400S",
            serial_number=serial,
        )

    @property
    def device(self) -> DeviceState:
        return self.hub.devices[self.serial]

    @property
    def available(self) -> bool:
        return self.device.connected

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.hub.listen(self._changed))

    @callback
    def _changed(self, serial: str) -> None:
        if serial == self.serial:
            self.async_write_ha_state()

    async def write(self, key: str, value: int) -> None:
        try:
            await self.hub.write(self.serial, key, value)
        except Unavailable as err:
            raise HomeAssistantError(str(err)) from err
