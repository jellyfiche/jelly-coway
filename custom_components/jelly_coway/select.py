"""Sensor sensitivity and the off timer."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.helpers.entity import EntityCategory

from .const import SENSITIVITIES, SENSITIVITY, TIMER, TIMERS
from .entity import CowayEntity, setup_platform


async def async_setup_entry(hass, entry, async_add_entities):
    def candidates(hub, serial):
        settings = hub.devices[serial].settings
        yield "sensitivity", SENSITIVITY in settings, lambda: Sensitivity(hub, serial, "sensitivity")
        yield "timer", TIMER in settings, lambda: Timer(hub, serial, "timer")

    setup_platform(entry, async_add_entities, candidates)


class Sensitivity(CowayEntity, SelectEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = list(SENSITIVITIES.values())

    @property
    def current_option(self):
        return SENSITIVITIES.get(self.device.settings.get(SENSITIVITY))

    async def async_select_option(self, option: str) -> None:
        await self.write(SENSITIVITY, next(k for k, v in SENSITIVITIES.items() if v == option))


class Timer(CowayEntity, SelectEntity):
    """The purifier counts the timer down, so a running timer shows the next option up."""

    _attr_options = list(TIMERS.values())

    @property
    def current_option(self):
        value = self.device.settings.get(TIMER)
        if value is None:
            return None
        return next((name for minutes, name in sorted(TIMERS.items()) if value <= minutes), None)

    async def async_select_option(self, option: str) -> None:
        minutes = next(k for k, v in TIMERS.items() if v == option)
        try:
            await self.write(TIMER, minutes)
        except Exception:
            # The read-back can already be a minute lower than what was set.
            reported = self.device.settings.get(TIMER)
            if reported is None or not (0 < minutes - reported <= 2):
                raise
