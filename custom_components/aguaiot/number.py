import logging

from homeassistant.components.number import NumberEntity, RestoreNumber
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
)

from .aguaiot import AguaIOTError
from .const import (
    DOMAIN,
    NUMBERS,
    PELLET_LOAD_DEFAULT_DURATION,
    PELLET_LOAD_DURATION,
    PELLET_LOAD_MAX_DURATION,
    PELLET_LOAD_MODE_REGISTERS,
)
from .entity_binding import setup_bound_entities
from .registers import DescriptionBinder

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, config_entry, async_add_entities):
    coordinator = config_entry.runtime_data
    agua = coordinator.agua

    binders = []
    entities = []
    for device in agua.devices:
        hybrid = "power_wood_set" in device.registers

        descriptions = [
            number
            for number in NUMBERS
            if (number.hybrid_only and hybrid)
            or (number.hybrid_exclude and not hybrid)
            or (not number.hybrid_only and not number.hybrid_exclude)
        ]
        binders.append(
            (
                DescriptionBinder(device, descriptions),
                lambda description, device=device: AguaIOTHeatingNumber(
                    coordinator, device, description
                ),
            )
        )
        if "load_pellet_set" in device.registers:
            entities.append(
                AguaIOTPelletLoadDuration(coordinator, device, PELLET_LOAD_DURATION)
            )

    setup_bound_entities(
        config_entry, coordinator, async_add_entities, binders, entities=entities
    )


class AguaIOTHeatingNumber(CoordinatorEntity, NumberEntity):
    """Number entity"""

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
    def native_value(self):
        """Return the state of the sensor."""
        return self._device.get_register_value(self.entity_description.key)

    @property
    def native_min_value(self):
        return self._device.get_register_value_min(self.entity_description.key)

    @property
    def native_max_value(self):
        return self._device.get_register_value_max(self.entity_description.key)

    async def async_set_native_value(self, value):
        try:
            await self._device.set_register_value(self.entity_description.key, value)
            await self.coordinator.async_request_refresh()
        except (ValueError, AguaIOTError) as err:
            raise HomeAssistantError(f"Failed to set value: {err}") from err


class AguaIOTPelletLoadDuration(AguaIOTHeatingNumber, RestoreNumber):
    """Duration of a pellet load, only kept in Home Assistant."""

    async def async_added_to_hass(self):
        """Restore the last duration."""
        await super().async_added_to_hass()
        if (last := await self.async_get_last_number_data()) and last.native_value:
            self._store(last.native_value)

    def _store(self, value):
        self.coordinator.pellet_load_duration[self._device.id_device] = int(value)

    @property
    def native_value(self):
        return min(
            self.coordinator.pellet_load_duration.get(
                self._device.id_device, PELLET_LOAD_DEFAULT_DURATION
            ),
            self.native_max_value,
        )

    @property
    def native_min_value(self):
        return self.entity_description.native_min_value

    @property
    def native_max_value(self):
        if PELLET_LOAD_MODE_REGISTERS <= set(self._device.registers):
            return PELLET_LOAD_MAX_DURATION
        return self._device.get_register_value_max("load_pellet_set")

    async def async_set_native_value(self, value):
        self._store(value)
        self.async_write_ha_state()
