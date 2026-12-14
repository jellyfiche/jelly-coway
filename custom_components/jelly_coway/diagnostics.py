"""Everything each purifier has reported, with its serial and MAC hidden."""

from __future__ import annotations


async def async_get_config_entry_diagnostics(hass, entry):
    hub = entry.runtime_data.hub
    return {
        "port": hub.port,
        "purifiers": [
            {
                "serial": "**REDACTED**",
                "mac": device.mac[:6] + "******" if device.mac else "",
                "connected": device.connected,
                "startup": device.startup,
                "settings": device.settings,
                "measurements": device.telemetry,
                "other_messages": device.other,
            }
            for device in hub.devices.values()
        ],
    }
