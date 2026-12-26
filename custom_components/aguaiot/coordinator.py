"""Update coordinator"""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .aguaiot import AguaIOTError, AguaIOTUnauthorized
from .bootstrap import retain_local_metadata
from .client import build_client
from .const import (
    CONF_BLE_BOOTSTRAP_DEVICES,
    CONF_CONNECTION_MODE,
    CONF_FAILURE_THRESHOLD,
    CONF_UPDATE_INTERVAL,
    CONNECTION_MODE_CLOUD,
    CONNECTION_MODE_FIXTURE,
    DEFAULT_FAILURE_THRESHOLD,
    DOMAIN,
)
from .eeprom import eeprom_daily_writes_for_device
from .fixture import FixtureAguaIOT

_LOGGER = logging.getLogger(__name__)


class AguaIOTDataUpdateCoordinator(DataUpdateCoordinator):
    """Class to manage fetching data from the API."""

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ConfigEntry,
    ) -> None:
        """Initialize."""
        update_interval = config_entry.options.get(CONF_UPDATE_INTERVAL, 60)
        failure_threshold = config_entry.options.get(
            CONF_FAILURE_THRESHOLD, DEFAULT_FAILURE_THRESHOLD
        )
        try:
            failure_threshold = int(failure_threshold)
        except (TypeError, ValueError):
            failure_threshold = DEFAULT_FAILURE_THRESHOLD
        self._failure_threshold = max(1, failure_threshold)
        self._consecutive_update_failures = 0
        self._initial_update_completed = False
        self._notify_auth_failure = False

        super().__init__(
            hass=hass,
            logger=_LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=update_interval),
            config_entry=config_entry,
        )

        self._cloud_cache_saved = False
        self.eeprom_writes_per_day: dict[str, int | None] = {}
        self.agua = build_client(hass, config_entry.data, config_entry.options)

    @property
    def connection_mode(self) -> str:
        """Return the active connection mode."""
        if isinstance(self.agua, FixtureAguaIOT):
            return CONNECTION_MODE_FIXTURE
        return self.config_entry.options.get(
            CONF_CONNECTION_MODE, CONNECTION_MODE_CLOUD
        )

    @property
    def failure_threshold(self) -> int:
        """Return the number of failed reads allowed per stove."""
        return self._failure_threshold

    async def _async_setup(self) -> None:
        """Connect to the AguaIOT platform"""
        try:
            await self.agua.connect()
            await self._async_persist_ble_bootstrap_if_needed()
        except AguaIOTUnauthorized as err:
            raise ConfigEntryAuthFailed("Agua IOT account login failed") from err
        except AguaIOTError as err:
            raise UpdateFailed("Could not connect to Agua IOT") from err

    async def _async_update_data(self) -> None:
        """Get the latest data."""
        try:
            await self.agua.update()
        except AguaIOTUnauthorized as err:
            self._notify_auth_failure = not self.last_update_success and not isinstance(
                self.last_exception, ConfigEntryAuthFailed
            )
            raise ConfigEntryAuthFailed("Agua IOT account login failed") from err
        except AguaIOTError as err:
            self._handle_update_failure("Could not refresh Agua IOT", err)
            return

        self._consecutive_update_failures = 0
        self._initial_update_completed = True
        await self._async_persist_ble_bootstrap_if_needed()
        await self._async_update_eeprom_usage()

    def _async_refresh_finished(self) -> None:
        """Publish a new auth failure when HA already considers the entry offline."""
        if self._notify_auth_failure:
            self._notify_auth_failure = False
            self.async_update_listeners()

    def _handle_update_failure(self, message: str, error: AguaIOTError) -> None:
        """Keep the last known values until too many consecutive reads fail.

        During the first refresh the failure is always raised, so Home Assistant
        retries the setup of this config entry and entities are only added once
        the devices have been read successfully.
        """
        self._consecutive_update_failures += 1
        if (
            not self._initial_update_completed
            or self._consecutive_update_failures >= self._failure_threshold
        ):
            raise UpdateFailed(message) from error

        _LOGGER.warning(
            "Failed to update %s (%s/%s consecutive failures); "
            "keeping the last known values.",
            self.name,
            self._consecutive_update_failures,
            self._failure_threshold,
        )

    async def _async_update_eeprom_usage(self) -> None:
        """Collect the EEPROM write counts for every stove."""
        usage: dict[str, int | None] = {}
        for device in self.agua.devices:
            try:
                usage[str(device.id_device)] = await eeprom_daily_writes_for_device(
                    self.hass, device, explicit_mac=device.wifi_mac
                )
            except AguaIOTError:
                usage[str(device.id_device)] = None
        self.eeprom_writes_per_day = usage

    async def _async_persist_ble_bootstrap_if_needed(self) -> None:
        """Persist bootstrap data when it is freshly learned from the cloud."""
        if isinstance(self.agua, FixtureAguaIOT):
            return

        # Cache the first complete cloud mapping for subsequent local connections.
        if self.connection_mode == CONNECTION_MODE_CLOUD:
            if self._cloud_cache_saved:
                return
            devices = [device.export_cache() for device in self.agua.devices]
            if devices and all(device.get("register_map") for device in devices):
                previous = self.config_entry.data.get(CONF_BLE_BOOTSTRAP_DEVICES) or []
                retain_local_metadata(devices, previous)
                if devices != previous:
                    self.hass.config_entries.async_update_entry(
                        self.config_entry,
                        data={
                            **self.config_entry.data,
                            CONF_BLE_BOOTSTRAP_DEVICES: devices,
                        },
                    )
                self._cloud_cache_saved = True
            return

        if not hasattr(self.agua, "cache_dirty") or not self.agua.cache_dirty:
            return

        updated_data = {
            **self.config_entry.data,
            CONF_BLE_BOOTSTRAP_DEVICES: self.agua.export_bootstrap_cache(),
        }
        self.hass.config_entries.async_update_entry(
            self.config_entry,
            data=updated_data,
        )
        self.agua.mark_cache_persisted()
