import asyncio
import logging

from homeassistant.components.button import ButtonEntity
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
)
from homeassistant.util import dt

from .aguaiot import AguaIOTError
from .const import (
    BUTTONS,
    CLOCK_REGISTERS,
    DOMAIN,
    PELLET_LOAD_DEFAULT_DURATION,
    PELLET_LOAD_MAX_DURATION,
    PELLET_LOAD_MODE_DELAY,
    PELLET_LOAD_MODE_REGISTERS,
    PELLET_LOAD_STOP,
    PELLET_LOAD_STOP_MARGIN,
)
from .registers import bind_descriptions

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, config_entry, async_add_entities):
    coordinator = config_entry.runtime_data
    agua = coordinator.agua

    buttons = []
    for device in agua.devices:
        for button in BUTTONS:
            if button.sync_clock and all(
                key in device.registers for key in CLOCK_REGISTERS
            ):
                buttons.append(AguaIOTClockSyncButton(coordinator, device, button))
        # The enable register depends on the stove state, so it drives
        # availability instead of creation.
        register_buttons = [button for button in BUTTONS if not button.sync_clock]
        for button in bind_descriptions(device, register_buttons, check_enabled=False):
            button_class = (
                AguaIOTPelletLoadButton if button.pellet_load else AguaIOTHeatingButton
            )
            buttons.append(button_class(coordinator, device, button))
            if button.pellet_load:
                buttons.append(
                    AguaIOTPelletStopButton(
                        coordinator, device, PELLET_LOAD_STOP, button.key
                    )
                )

    async_add_entities(buttons, True)


class AguaIOTButton(CoordinatorEntity, ButtonEntity):
    """Base button entity."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, device, description):
        """Initialize the button."""
        super().__init__(coordinator)
        self._device = device
        self.entity_description = description

    @property
    def unique_id(self):
        """Return a unique ID."""
        return f"{self._device.id_device}_{self.entity_description.key}"

    @property
    def name(self):
        """Return the name of the device, if any."""
        return self.entity_description.name

    @property
    def device_info(self):
        """Return the device info."""
        return DeviceInfo(
            identifiers={(DOMAIN, self._device.id_device)},
            name=self._device.name,
            manufacturer="Micronova",
            model=self._device.name_product,
        )


class AguaIOTHeatingButton(AguaIOTButton):
    """Button entity"""

    @property
    def available(self):
        """Only available when the stove accepts the command."""
        key = self.entity_description.key
        # Without a read value the stove state, and so the enable state, is unknown
        return (
            super().available
            and self._device.get_register_value(key) is not None
            and self._device.get_register_enabled(key)
        )

    async def async_press(self):
        """Press the button."""
        try:
            await self._device.set_register_value(self.entity_description.key, 0)
            await self.coordinator.async_request_refresh()
        except AguaIOTError as err:
            raise HomeAssistantError(
                f"Failed to press '{self._device.name} {self.entity_description.name}': {err}"
            ) from err


class AguaIOTPelletLoadButton(AguaIOTHeatingButton):
    """Button that runs the auger for a while to load pellets.

    The set register takes the duration of the load in seconds. The enable
    register only allows it while the stove is off.

    On its own that register only runs the smoke fan. The remote control also
    has stpr_set at its maximum (237) while the auger turns. The stove clears
    that register when a load starts, so it is written after the start.
    """

    async def async_press(self):
        """Start loading pellets."""
        async with self.coordinator.pellet_load_lock:
            await self._async_load()

    async def _async_load(self):
        key = self.entity_description.key
        has_mode = PELLET_LOAD_MODE_REGISTERS <= set(self._device.registers)
        max_duration = (
            PELLET_LOAD_MAX_DURATION
            if has_mode
            else self._device.get_register_value_max(key)
        )
        duration = min(
            self.coordinator.pellet_load_duration.get(
                self._device.id_device, PELLET_LOAD_DEFAULT_DURATION
            ),
            max_duration,
        )
        try:
            # The last known state can be outdated. Never load pellets into a
            # stove that was started in the meantime.
            await self._device.update()
            if not self._device.get_register_enabled(key):
                raise HomeAssistantError(
                    f"'{self._device.name}' can only load pellets while it is off"
                )
            items = {key: duration}
            if has_mode:
                items = {"toutp_set": duration, **items}
            await self._device.set_register_values(
                items, max_values={key: max_duration}
            )
            if has_mode:
                # Started before the write, so that it also covers a write
                # that reaches the stove but reports an error.
                self.coordinator.config_entry.async_create_background_task(
                    self.hass,
                    self._async_stop_auger(duration + PELLET_LOAD_STOP_MARGIN),
                    "aguaiot pellet load stop",
                )
                await asyncio.sleep(PELLET_LOAD_MODE_DELAY)
                await self._device.set_register_value(
                    "stpr_set", self._device.get_register_value_max("stpr_set")
                )
            await self.coordinator.async_request_refresh()
        except (ValueError, AguaIOTError) as err:
            raise HomeAssistantError(
                f"Failed to load pellets on '{self._device.name}': {err}"
            ) from err

    async def _async_stop_auger(self, delay):
        """Clear stpr_set after the load if the stove did not do so itself."""
        await asyncio.sleep(delay)
        for _ in range(5):
            try:
                await self._device.update()
                if not self._device.get_register_enabled(self.entity_description.key):
                    return
                if not self._device.get_register_value("stpr_set"):
                    _LOGGER.warning("Pellet load: stpr is 0 after the load")
                    return
                _LOGGER.warning("Pellet load: stpr still set, writing 0")
                await self._device.set_register_value("stpr_set", 0)
            except (ValueError, AguaIOTError) as err:
                _LOGGER.warning("Pellet load: stop check failed: %s", err)
            await asyncio.sleep(2)


class AguaIOTPelletStopButton(AguaIOTButton):
    """Button that ends a pellet load before its countdown does."""

    def __init__(self, coordinator, device, description, load_key):
        """Initialize the button."""
        super().__init__(coordinator, device, description)
        self._load_key = load_key

    @property
    def available(self):
        """Only available when the stove can load pellets."""
        return (
            super().available
            and self._device.get_register_value(self._load_key) is not None
            and self._device.get_register_enabled(self._load_key)
        )

    async def async_press(self):
        """Stop loading pellets."""
        async with self.coordinator.pellet_load_lock:
            try:
                await self._device.update()
                if not self._device.get_register_enabled(self._load_key):
                    raise HomeAssistantError(
                        f"'{self._device.name}' is not off, so it is not loading pellets"
                    )
                items = {self._load_key: 0}
                if PELLET_LOAD_MODE_REGISTERS <= set(self._device.registers):
                    # The auger first
                    items = {"stpr_set": 0, "toutp_set": 0, **items}
                await self._device.set_register_values(items)
                await self.coordinator.async_request_refresh()
            except (ValueError, AguaIOTError) as err:
                raise HomeAssistantError(
                    f"Failed to stop the pellet load on '{self._device.name}': {err}"
                ) from err


class AguaIOTClockSyncButton(AguaIOTButton):
    """Button that synchronizes the stove clock with Home Assistant."""

    async def async_press(self):
        """Synchronize the stove clock."""
        try:
            await self._device.sync_clock(dt.now())
            await self.coordinator.async_request_refresh()
        except (ValueError, AguaIOTError) as err:
            raise HomeAssistantError(
                f"Failed to synchronize the clock of '{self._device.name}': {err}"
            ) from err
