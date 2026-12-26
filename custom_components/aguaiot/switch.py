from homeassistant.components.switch import SwitchEntity
from homeassistant.exceptions import HomeAssistantError

from .aguaiot import AguaIOTError
from .const import SWITCHES
from .entity import AguaIOTRegisterEntity
from .entity_binding import setup_bound_entities
from .registers import DescriptionBinder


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


class AguaIOTHeatingSwitch(AguaIOTRegisterEntity, SwitchEntity):
    """Switch entity"""

    @property
    def is_on(self):
        """Return the state of the switch, None while the value is unknown."""
        value = self._device.get_register_value(self.entity_description.key)
        if value is None:
            return None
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
