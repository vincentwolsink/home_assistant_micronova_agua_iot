"""Common Home Assistant entities for a Micronova stove."""

from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN


class AguaIOTDeviceEntity(CoordinatorEntity):
    """A coordinator entity belonging to a single stove."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, device):
        super().__init__(coordinator)
        self._device = device

    @property
    def device_info(self):
        return DeviceInfo(
            identifiers={(DOMAIN, self._device.id_device)},
            name=self._device.name,
            manufacturer="Micronova",
            model=self._device.name_product,
        )

    @property
    def available(self) -> bool:
        return super().available and self._device.is_available(
            self.coordinator.failure_threshold
        )


class AguaIOTRegisterEntity(AguaIOTDeviceEntity):
    """An entity whose identity and name come from a register description."""

    def __init__(self, coordinator, device, description):
        super().__init__(coordinator, device)
        self.entity_description = description

    @property
    def unique_id(self):
        return f"{self._device.id_device}_{self.entity_description.key}"

    @property
    def name(self):
        return self.entity_description.name
