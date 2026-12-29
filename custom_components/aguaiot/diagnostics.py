from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant

TO_REDACT = {
    CONF_PASSWORD,
    CONF_EMAIL,
    "mqtt_settings",
    "reg_code",
    "security_code",
    "assistance_code",
    "Security",
    "Authorization",
    "authorization",
    "token",
    "access_token",
    "refresh_token",
    "device_info",
    "id",
    "id_device",
    "entry_id",
    "unique_id",
    "uuid",
    "product_serial",
    "mac",
    "name",
    "title",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, config_entry: ConfigEntry
) -> dict[str, Any]:
    """Export technical register data without device identity or credentials."""
    coordinator = config_entry.runtime_data
    devices = {
        f"stove_{index}": {
            register: device.get_register(register) for register in device.registers
        }
        for index, device in enumerate(coordinator.agua.devices, start=1)
    }
    return async_redact_data(
        {
            "entry": config_entry.as_dict(),
            "devices": devices,
        },
        TO_REDACT,
    )
