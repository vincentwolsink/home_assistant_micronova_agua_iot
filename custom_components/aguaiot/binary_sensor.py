from homeassistant.components.binary_sensor import BinarySensorEntity

from .const import BINARY_SENSORS
from .entity import AguaIOTRegisterEntity
from .entity_binding import setup_bound_entities
from .registers import DescriptionBinder


async def async_setup_entry(hass, config_entry, async_add_entities):
    coordinator = config_entry.runtime_data
    agua = coordinator.agua

    binders = []
    for device in agua.devices:
        hybrid = "power_wood_set" in device.registers

        descriptions = [
            sensor for sensor in BINARY_SENSORS if not sensor.hybrid_only or hybrid
        ]
        binders.append(
            (
                DescriptionBinder(device, descriptions),
                lambda description, device=device: AguaIOTHeatingBinarySensor(
                    coordinator, device, description
                ),
            )
        )

    setup_bound_entities(config_entry, coordinator, async_add_entities, binders)


class AguaIOTHeatingBinarySensor(AguaIOTRegisterEntity, BinarySensorEntity):
    """Binary sensor entity"""

    @property
    def icon(self):
        if self.is_on:
            return self.entity_description.icon_on or self.entity_description.icon
        else:
            return self.entity_description.icon

    @property
    def is_on(self):
        """Return the state of the sensor, None while the value is unknown."""
        value = self._device.get_register_value(self.entity_description.key)
        if value is None:
            return None
        return bool(value)
