import logging

from homeassistant.components.switch import SwitchEntity
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
)

from .aguaiot import AguaIOTError
from .const import DOMAIN, SWITCHES
from .entity_binding import setup_bound_entities
from .registers import DescriptionBinder

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, config_entry, async_add_entities):
    coordinator = config_entry.runtime_data
    agua = coordinator.agua

    setup_bound_entities(
        config_entry,
        coordinator,
        async_add_entities,
        [
            (
                DescriptionBinder(device, SWITCHES),
                lambda description, device=device: AguaIOTHeatingSwitch(
                    coordinator, device, description
                ),
            )
            for device in agua.devices
        ],
    )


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
    def available(self):
        """Return if the stove accepts the setting in its current state."""
        if not super().available:
            return False
        if not self.entity_description.force_enabled:
            return True
        key = self.entity_description.key
        return self._device.get_register_value(
            key
        ) is not None and self._device.get_register_enabled(key)

    @property
    def is_on(self):
        """Return the state of the switch, None while the value is unknown."""
        value = self._device.get_register_value(self.entity_description.key)
        if value is None:
            return None
        if self.entity_description.on_value is not None:
            return value == self.entity_description.on_value
        return bool(value)

    async def async_turn_off(self):
        """Turn device off."""
        try:
            await self._device.set_register_value(self.entity_description.key, 0)
            await self.coordinator.async_request_refresh()
        except AguaIOTError as err:
            raise HomeAssistantError(
                f"Failed to turn off '{self._device.name} {self.entity_description.name}': {err}"
            ) from err

    async def async_turn_on(self):
        """Turn device on."""
        try:
            await self._device.set_register_value(self.entity_description.key, 1)
            await self.coordinator.async_request_refresh()
        except AguaIOTError as err:
            raise HomeAssistantError(
                f"Failed to turn on '{self._device.name} {self.entity_description.name}': {err}"
            ) from err
