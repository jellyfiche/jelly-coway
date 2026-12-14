"""Coway Airmega 400S, controlled on the home network without Coway's cloud."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.storage import Store

from .const import CONF_PORT, DEFAULT_PORT, DOMAIN
from .hub import Hub
from .tls import server_context

PLATFORMS = [Platform.BINARY_SENSOR, Platform.FAN, Platform.SELECT, Platform.SENSOR, Platform.SWITCH]
SAVE_DELAY = 30


@dataclass
class Runtime:
    hub: Hub
    store: Store


type CowayConfigEntry = ConfigEntry[Runtime]


async def async_setup_entry(hass: HomeAssistant, entry: CowayConfigEntry) -> bool:
    store: Store = Store(hass, 1, f"{DOMAIN}.devices")
    known = await store.async_load() or {}
    context = await hass.async_add_executor_job(server_context, Path(hass.config.path(DOMAIN)))
    hub = Hub(context, entry.data.get(CONF_PORT, DEFAULT_PORT), known=known)
    try:
        await hub.start()
    except OSError as err:
        raise ConfigEntryNotReady(f"Could not listen on port {hub.port}: {err}") from err
    entry.async_on_unload(hub.listen(lambda _serial: store.async_delay_save(hub.snapshot, SAVE_DELAY)))
    entry.runtime_data = Runtime(hub, store)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: CowayConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.hub.stop()
        await entry.runtime_data.store.async_save(entry.runtime_data.hub.snapshot())
    return unloaded
