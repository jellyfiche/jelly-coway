"""Power, three speeds, and the Auto, Sleep and Eco modes."""

from __future__ import annotations

import math

from homeassistant.components.fan import FanEntity, FanEntityFeature

from .const import MODE, MODES, POWER, SPEED
from .entity import CowayEntity, setup_platform


async def async_setup_entry(hass, entry, async_add_entities):
    setup_platform(
        entry, async_add_entities, lambda hub, serial: [("fan", True, lambda: CowayFan(hub, serial, "fan"))]
    )


class CowayFan(CowayEntity, FanEntity):
    _attr_name = None
    _attr_speed_count = 3
    _attr_preset_modes = list(MODES.values())
    _attr_supported_features = (
        FanEntityFeature.SET_SPEED
        | FanEntityFeature.PRESET_MODE
        | FanEntityFeature.TURN_ON
        | FanEntityFeature.TURN_OFF
    )

    @property
    def is_on(self):
        power = self.device.settings.get(POWER)
        return None if power is None else bool(power)

    @property
    def percentage(self):
        if self.is_on is False:
            return 0
        speed = self.device.settings.get(SPEED)
        return round(speed * 100 / 3) if speed in (1, 2, 3) else None

    @property
    def preset_mode(self):
        return MODES.get(self.device.settings.get(MODE))

    async def async_set_percentage(self, percentage: int) -> None:
        if percentage == 0:
            await self.async_turn_off()
            return
        if self.is_on is False:
            await self.write(POWER, 1)
        await self.write(SPEED, max(1, min(3, math.ceil(percentage * 3 / 100))))

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        if self.is_on is False:
            await self.write(POWER, 1)
        await self.write(MODE, next(k for k, v in MODES.items() if v == preset_mode))

    async def async_turn_on(self, percentage=None, preset_mode=None, **kwargs) -> None:
        if self.is_on is not True:
            await self.write(POWER, 1)
        if preset_mode is not None:
            await self.async_set_preset_mode(preset_mode)
        elif percentage is not None:
            await self.async_set_percentage(percentage)

    async def async_turn_off(self, **kwargs) -> None:
        await self.write(POWER, 0)
