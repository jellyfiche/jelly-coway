"""The purifier's lights (display and air quality ring)."""

from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.helpers.entity import EntityCategory

from .const import LIGHT
from .entity import CowayEntity, setup_platform


async def async_setup_entry(hass, entry, async_add_entities):
    setup_platform(
        entry,
        async_add_entities,
        lambda hub, serial: [
            ("lights", LIGHT in hub.devices[serial].settings, lambda: Lights(hub, serial, "lights"))
        ],
    )


class Lights(CowayEntity, SwitchEntity):
    _attr_entity_category = EntityCategory.CONFIG

    @property
    def is_on(self):
        value = self.device.settings.get(LIGHT)
        return None if value is None else value != 0

    async def async_turn_on(self, **kwargs) -> None:
        await self.write(LIGHT, 2)

    async def async_turn_off(self, **kwargs) -> None:
        await self.write(LIGHT, 0)
