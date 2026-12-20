import logging

from homeassistant.components.select import SelectEntity
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
)

from .aguaiot import AguaIOTError
from .const import DOMAIN, SELECTS
from .registers import bind_descriptions, register_disabled

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, config_entry, async_add_entities):
    coordinator = config_entry.runtime_data
    agua = coordinator.agua

    selects = []
    for device in agua.devices:
        for select in bind_descriptions(device, SELECTS):
            selects.append(AguaIOTHeatingSelect(coordinator, device, select))

    async_add_entities(selects, True)


class AguaIOTHeatingSelect(CoordinatorEntity, SelectEntity):
    """Select entity"""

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
    def current_option(self):
        return self._device.get_register_value_description(self.entity_description.key)

    @property
    def options(self):
        return list(
            self._device.get_register_value_options(
                self.entity_description.key
            ).values()
        )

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

    async def async_select_option(self, option):
        self._raise_if_disabled()
        try:
            await self._device.set_register_value_description(
                self.entity_description.key, option
            )
            await self.coordinator.async_request_refresh()
        except (ValueError, AguaIOTError) as err:
            raise HomeAssistantError(f"Failed to set value: {err}") from err
