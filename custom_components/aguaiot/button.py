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
    PELLET_LOAD_STOP,
)
from .pellet_load import PelletLoad
from .registers import bind_descriptions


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
            if button.pellet_load:
                load = PelletLoad(coordinator, device, button.key)
                coordinator.pellet_loads[device.id_device] = load
                buttons.append(
                    AguaIOTPelletLoadButton(coordinator, device, button, load)
                )
                buttons.append(
                    AguaIOTPelletStopButton(coordinator, device, PELLET_LOAD_STOP, load)
                )
            else:
                buttons.append(AguaIOTHeatingButton(coordinator, device, button))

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


class AguaIOTPelletLoadButton(AguaIOTButton):
    """Button that runs the auger for a while to load pellets."""

    def __init__(self, coordinator, device, description, load):
        """Initialize the button."""
        super().__init__(coordinator, device, description)
        self._load = load

    @property
    def available(self):
        """Only available when the stove can load pellets."""
        return super().available and self._load.available

    async def async_press(self):
        """Start loading pellets."""
        await self._load.async_start(
            self.coordinator.pellet_load_duration.get(
                self._device.id_device, PELLET_LOAD_DEFAULT_DURATION
            )
        )
        await self.coordinator.async_request_refresh()


class AguaIOTPelletStopButton(AguaIOTPelletLoadButton):
    """Button that ends a pellet load before its countdown does."""

    async def async_press(self):
        """Stop loading pellets."""
        await self._load.async_stop()
        await self.coordinator.async_request_refresh()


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
