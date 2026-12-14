"""Filter alerts, and whether the purifier is connected."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.helpers.entity import EntityCategory

from .const import MAX2_ALERT, PREFILTER_ALERT
from .entity import CowayEntity, setup_platform

ALERTS = {"prefilter_alert": PREFILTER_ALERT, "max2_alert": MAX2_ALERT}


async def async_setup_entry(hass, entry, async_add_entities):
    def candidates(hub, serial):
        settings = hub.devices[serial].settings
        for key, code in ALERTS.items():
            yield key, code in settings, lambda key=key: FilterAlert(hub, serial, key)
        yield "connection", True, lambda: Connection(hub, serial, "connection")

    setup_platform(entry, async_add_entities, candidates)


class FilterAlert(CowayEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def is_on(self):
        value = self.device.settings.get(ALERTS[self._attr_translation_key])
        return None if value is None else bool(value)


class Connection(CowayEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self):
        return self.device.connected
