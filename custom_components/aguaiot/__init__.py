"""Support for Micronova Agua IOT heating devices."""

import asyncio

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant

from .account import account_unique_id
from .const import DOMAIN, PLATFORMS
from .coordinator import AguaIOTDataUpdateCoordinator


async def async_migrate_entry(hass: HomeAssistant, config_entry: ConfigEntry) -> bool:
    """Assign the account ID to existing entries without changing device IDs."""
    if config_entry.version != 1:
        return False

    if config_entry.minor_version < 2:
        unique_id = config_entry.unique_id
        if unique_id is None:
            candidate = account_unique_id(config_entry.data)
            existing = hass.config_entries.async_entry_for_domain_unique_id(
                DOMAIN, candidate
            )
            if existing is None:
                unique_id = candidate
        hass.config_entries.async_update_entry(
            config_entry, unique_id=unique_id, minor_version=2
        )
    return True


async def async_setup_entry(hass: HomeAssistant, config_entry: ConfigEntry) -> bool:
    """Set up AguaIOT entry."""
    coordinator = AguaIOTDataUpdateCoordinator(
        hass=hass,
        config_entry=config_entry,
    )
    config_entry.runtime_data = coordinator

    try:
        await coordinator.async_config_entry_first_refresh()
        await hass.config_entries.async_forward_entry_setups(config_entry, PLATFORMS)
    except (Exception, asyncio.CancelledError):
        # HA may retry setup with a new coordinator. Release this attempt's client.
        if hasattr(coordinator.agua, "close"):
            await coordinator.agua.close()
        raise

    # Services
    async def async_close_connection(event: Event) -> None:
        """Close AguaIOT connection on HA Stop."""
        if hasattr(coordinator.agua, "close"):
            await coordinator.agua.close()

    config_entry.async_on_unload(
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, async_close_connection)
    )
    return True


async def async_unload_entry(hass: HomeAssistant, config_entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(
        config_entry, PLATFORMS
    )
    if unload_ok:
        coordinator: AguaIOTDataUpdateCoordinator = config_entry.runtime_data
        if hasattr(coordinator.agua, "close"):
            await coordinator.agua.close()
    return unload_ok
