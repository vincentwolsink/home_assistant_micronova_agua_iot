"""Pellet load of a stove that is off."""

from __future__ import annotations

import asyncio
import logging

from homeassistant.exceptions import HomeAssistantError

from .aguaiot import AguaIOTError
from .const import (
    PELLET_LOAD_CHECK_ATTEMPTS,
    PELLET_LOAD_CHECK_INTERVAL,
    PELLET_LOAD_MAX_DURATION,
    PELLET_LOAD_MODE_DELAY,
    PELLET_LOAD_MODE_REGISTERS,
    PELLET_LOAD_STOP_MARGIN,
)

_LOGGER = logging.getLogger(__name__)


class PelletLoad:
    """Start, stop and check the pellet load of one stove.

    The set register takes the duration of the load in seconds. The enable
    register only allows it while the stove is off.

    On its own that register only runs the smoke fan. The remote control also
    has stpr_set at its maximum (237) while the auger turns. The stove clears
    that register when a load starts, so it is written after the start.
    """

    def __init__(self, coordinator, device, key):
        """Initialize the pellet load."""
        self._coordinator = coordinator
        self._device = device
        self._key = key
        # Keeps the writes of a start, a stop and the check apart
        self._lock = asyncio.Lock()
        # Check of the last load. A new load or a stop replaces it, so the check
        # of an earlier load never stops a later one.
        self._check_task: asyncio.Task | None = None

    @property
    def _has_mode(self):
        return PELLET_LOAD_MODE_REGISTERS <= set(self._device.registers)

    @property
    def available(self):
        """Return True when the stove is known to accept a load."""
        return self._device.get_register_value(
            self._key
        ) is not None and self._device.get_register_enabled(self._key)

    @property
    def max_duration(self):
        """Return the longest load in seconds."""
        if self._has_mode:
            return PELLET_LOAD_MAX_DURATION
        return self._device.get_register_value_max(self._key)

    async def async_start(self, duration):
        """Load pellets for a number of seconds."""
        duration = min(duration, self.max_duration)
        async with self._lock:
            try:
                # The last known state can be outdated. Never load pellets into
                # a stove that was started in the meantime.
                await self._device.update()
                if not self._device.get_register_enabled(self._key):
                    raise HomeAssistantError(
                        f"'{self._device.name}' can only load pellets while it is off"
                    )
                items = {self._key: duration}
                if self._has_mode:
                    items = {"toutp_set": duration, **items}
                await self._device.set_register_values(
                    items, max_values={self._key: self.max_duration}
                )
                if self._has_mode:
                    # Started before the write, so that it also covers a write
                    # that reaches the stove but reports an error.
                    self._start_check(duration + PELLET_LOAD_STOP_MARGIN)
                    await asyncio.sleep(PELLET_LOAD_MODE_DELAY)
                    await self._device.set_register_value(
                        "stpr_set", self._device.get_register_value_max("stpr_set")
                    )
            except (ValueError, AguaIOTError) as err:
                raise HomeAssistantError(
                    f"Failed to load pellets on '{self._device.name}': {err}"
                ) from err

    async def async_stop(self):
        """End the load before its countdown does."""
        async with self._lock:
            try:
                await self._device.update()
                if not self._device.get_register_enabled(self._key):
                    raise HomeAssistantError(
                        f"'{self._device.name}' is not off, so it is not loading pellets"
                    )
                items = {self._key: 0}
                if self._has_mode:
                    # The auger first
                    items = {"stpr_set": 0, "toutp_set": 0, **items}
                await self._device.set_register_values(items)
            except (ValueError, AguaIOTError) as err:
                raise HomeAssistantError(
                    f"Failed to stop the pellet load on '{self._device.name}': {err}"
                ) from err
            self._cancel_check()

    async def async_close(self):
        """Stop a load that is still running, as nothing checks it afterwards."""
        if self._check_task is None or self._check_task.done():
            return
        try:
            await self.async_stop()
        except HomeAssistantError as err:
            _LOGGER.warning("%s", err)

    def _cancel_check(self):
        if self._check_task is not None:
            self._check_task.cancel()
            self._check_task = None

    def _start_check(self, delay):
        self._cancel_check()
        self._check_task = self._coordinator.config_entry.async_create_background_task(
            self._coordinator.hass,
            self._async_check_stopped(delay),
            "aguaiot pellet load check",
        )

    async def _async_check_stopped(self, delay):
        """Clear stpr_set after the load if the stove did not do so itself."""
        await asyncio.sleep(delay)
        for _ in range(PELLET_LOAD_CHECK_ATTEMPTS):
            async with self._lock:
                try:
                    if await self._async_ensure_stopped():
                        return
                except (ValueError, AguaIOTError) as err:
                    _LOGGER.debug("Check of the pellet load failed: %s", err)
            await asyncio.sleep(PELLET_LOAD_CHECK_INTERVAL)
        _LOGGER.warning(
            "Could not confirm that '%s' stopped loading pellets", self._device.name
        )

    async def _async_ensure_stopped(self):
        """Return True when the auger is known to be released."""
        await self._device.update()
        if self._device.get_register_enable_unread(self._key):
            return False
        if not self._device.get_register_enabled(self._key):
            # The stove was started, so the register is no longer ours
            return True
        value = self._device.get_register_value("stpr_set")
        if value is None:
            return False
        if value == 0:
            return True
        _LOGGER.warning(
            "'%s' did not end the pellet load itself, stopping it", self._device.name
        )
        await self._device.set_register_value("stpr_set", 0)
        # Confirmed by the next read
        return False
