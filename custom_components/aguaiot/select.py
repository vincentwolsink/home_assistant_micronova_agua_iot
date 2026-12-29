from homeassistant.components.select import SelectEntity
from homeassistant.exceptions import HomeAssistantError

from .aguaiot import AguaIOTError
from .const import SELECTS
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
                DescriptionBinder(device, SELECTS),
                lambda description, device=device: AguaIOTHeatingSelect(
                    coordinator, device, description
                ),
            )
            for device in agua.devices
        ],
    )


class AguaIOTHeatingSelect(AguaIOTRegisterEntity, SelectEntity):
    """Select entity"""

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

    async def async_select_option(self, option):
        try:
            await self._device.set_register_value_description(
                self.entity_description.key, option
            )
            await self.coordinator.async_request_refresh()
        except (ValueError, AguaIOTError) as err:
            raise HomeAssistantError(f"Failed to set value: {err}") from err
