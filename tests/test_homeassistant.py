"""The integration inside Home Assistant, with a pretend purifier. Skipped without the HA test kit."""
import asyncio
import importlib.util

import pytest

if importlib.util.find_spec("pytest_homeassistant_custom_component") is None:
    pytest.skip("Home Assistant test kit not installed", allow_module_level=True)

from pytest_homeassistant_custom_component.common import MockConfigEntry

from tests.test_hub import SERIAL, purifier


async def test_entities_and_commands(hass, enable_custom_integrations, socket_enabled):
    entry = MockConfigEntry(domain="jelly_coway", data={"port": 0})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    hub = entry.runtime_data.hub
    settings = {"0001": 1, "0002": 1, "0003": 1, "0007": 2, "0008": 0, "000A": 2, "000E": 1, "0018": 0}
    task = asyncio.create_task(purifier(hub.port, settings))
    for _ in range(100):
        await asyncio.sleep(0.05)
        if hass.states.get("select.airmega_400s_off_timer"):
            break
    await hass.async_block_till_done()
    fan = hass.states.get("fan.airmega_400s")
    assert fan.state == "on" and fan.attributes["preset_mode"] == "smart" and fan.attributes["percentage"] == 33
    assert hass.states.get("sensor.airmega_400s_pm2_5").state == "7"
    assert hass.states.get("sensor.airmega_400s_pre_filter_life_left").state == "60"
    assert hass.states.get("switch.airmega_400s_lights").state == "on"
    assert hass.states.get("select.airmega_400s_sensor_sensitivity").state == "moderate"
    assert hass.states.get("binary_sensor.airmega_400s_pre_filter").state == "off"
    await hass.services.async_call("fan", "set_percentage", {"entity_id": "fan.airmega_400s", "percentage": 100}, blocking=True)
    assert settings["0003"] == 3
    await hass.services.async_call("fan", "turn_off", {"entity_id": "fan.airmega_400s"}, blocking=True)
    assert hass.states.get("fan.airmega_400s").state == "off"
    await hass.services.async_call("select", "select_option", {"entity_id": "select.airmega_400s_off_timer", "option": "4_hours"}, blocking=True)
    assert settings["0008"] == 240
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    for _ in range(40):
        await asyncio.sleep(0.05)
        if hass.states.get("fan.airmega_400s").state == "unavailable":
            break
    assert hass.states.get("fan.airmega_400s").state == "unavailable"
    assert hass.states.get("binary_sensor.airmega_400s_connection").state == "off"
    assert await hass.config_entries.async_unload(entry.entry_id)
