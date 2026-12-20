import logging

from homeassistant.components.switch import SwitchEntity
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
)

from .aguaiot import AguaIOTError
from .const import DOMAIN, SWITCHES
from .registers import bind_descriptions, register_disabled

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, config_entry, async_add_entities):
    coordinator = config_entry.runtime_data
    agua = coordinator.agua

    switches = []
    for device in agua.devices:
        for switch in bind_descriptions(device, SWITCHES):
            switches.append(AguaIOTHeatingSwitch(coordinator, device, switch))

    async_add_entities(switches, True)


class AguaIOTHeatingSwitch(CoordinatorEntity, SwitchEntity):
    """Switch entity"""

    _attr_has_entity_name = True

    def __init__(self, coordinator, device, description):
        """Initialize the thermostat."""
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

    @property
    def is_on(self):
        """Return the state of the switch, None while its value is unread."""
        value = self._device.get_register_value(self.entity_description.key)
        if value is None:
            return None
        return bool(value)

    @property
    def available(self):
        """Unavailable when a read enable register disables the register."""
        return super().available and not register_disabled(
            self._device, self.entity_description
        )

    def _raise_if_disabled(self):
        if register_disabled(self._device, self.entity_description):
            raise HomeAssistantError(
                f"'{self._device.name} {self.entity_description.name}' is disabled on this device"
            )

    async def async_turn_off(self):
        """Turn device off."""
        self._raise_if_disabled()
        try:
            await self._device.set_register_value(self.entity_description.key, 0)
            await self.coordinator.async_request_refresh()
        except AguaIOTError as err:
            raise HomeAssistantError(
                f"Failed to turn off '{self._device.name} {self.entity_description.name}': {err}"
            ) from err

    async def async_turn_on(self):
        """Turn device on."""
        self._raise_if_disabled()
        try:
            await self._device.set_register_value(self.entity_description.key, 1)
            await self.coordinator.async_request_refresh()
        except AguaIOTError as err:
            raise HomeAssistantError(
                f"Failed to turn on '{self._device.name} {self.entity_description.name}': {err}"
            ) from err
