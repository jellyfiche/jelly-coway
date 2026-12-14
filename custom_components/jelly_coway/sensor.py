"""What the purifier measures and reports."""

from __future__ import annotations

from datetime import UTC, datetime

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import LIGHT_LUX, PERCENTAGE, UnitOfTime

try:  # newer Home Assistant
    from homeassistant.const import UnitOfDensity

    MICROGRAMS = UnitOfDensity.MICROGRAMS_PER_CUBIC_METER
except ImportError:  # older Home Assistant
    from homeassistant.const import CONCENTRATION_MICROGRAMS_PER_CUBIC_METER as MICROGRAMS
from homeassistant.helpers.entity import EntityCategory

from .const import AIR_QUALITY_LEVEL, ILLUMINANCE, MAX2_USED, PM10, PM25, PREFILTER_USED, TIMER
from .entity import CowayEntity, setup_platform

# key: (measurement code, device class, unit, convert "used %" to "remaining %")
MEASUREMENTS = {
    "pm25": (PM25, SensorDeviceClass.PM25, MICROGRAMS, False),
    "pm10": (PM10, SensorDeviceClass.PM10, MICROGRAMS, False),
    "illuminance": (ILLUMINANCE, SensorDeviceClass.ILLUMINANCE, LIGHT_LUX, False),
    "prefilter_remaining": (PREFILTER_USED, None, PERCENTAGE, True),
    "max2_remaining": (MAX2_USED, None, PERCENTAGE, True),
}


async def async_setup_entry(hass, entry, async_add_entities):
    def candidates(hub, serial):
        device = hub.devices[serial]
        for key, spec in MEASUREMENTS.items():
            yield key, spec[0] in device.telemetry, lambda key=key: Measurement(hub, serial, key)
        yield (
            "air_quality_level",
            any(code in device.settings for code in AIR_QUALITY_LEVEL),
            lambda: AirQualityLevel(hub, serial, "air_quality_level"),
        )
        yield "timer_remaining", TIMER in device.settings, lambda: TimerRemaining(hub, serial, "timer_remaining")
        yield "last_seen", True, lambda: LastSeen(hub, serial, "last_seen")

    setup_platform(entry, async_add_entities, candidates)


class Measurement(CowayEntity, SensorEntity):
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, hub, serial, key):
        super().__init__(hub, serial, key)
        self._code, self._attr_device_class, self._attr_native_unit_of_measurement, self._remaining = MEASUREMENTS[key]
        if self._remaining:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self):
        value = self.device.telemetry.get(self._code)
        if value is None:
            return None
        if self._remaining:
            return 100 - value if 0 <= value <= 100 else None
        return value


class AirQualityLevel(CowayEntity, SensorEntity):
    """The purifier's own grade of the air; 1 is the cleanest."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self):
        settings = self.device.settings
        return next((settings[code] for code in AIR_QUALITY_LEVEL if code in settings), None)


class TimerRemaining(CowayEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_entity_registry_enabled_default = False

    @property
    def native_value(self):
        return self.device.settings.get(TIMER)


class LastSeen(CowayEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self):
        seen = self.device.last_seen
        return datetime.fromtimestamp(seen, UTC) if seen else None
