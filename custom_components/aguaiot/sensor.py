import numbers
from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory
from homeassistant.exceptions import ConfigEntryAuthFailed

from .const import (
    CONNECTION_MODE_BLUETOOTH,
    CONNECTION_MODE_CLOUD,
    CONNECTION_MODE_FIXTURE,
    CONNECTION_MODE_LOCAL_MQTT,
    SENSORS,
)
from .entity import AguaIOTDeviceEntity, AguaIOTRegisterEntity
from .entity_binding import setup_bound_entities
from .registers import DescriptionBinder


@dataclass(frozen=True, kw_only=True)
class DiagnosticDescription(SensorEntityDescription):
    """Describe a diagnostic value derived from runtime state."""

    value_fn: Callable


def _last_update_error(coordinator, device):
    """Report a shared account failure on each device under the account."""
    if not coordinator.last_update_success and isinstance(
        getattr(coordinator, "last_exception", None), ConfigEntryAuthFailed
    ):
        return "authentication"
    return device.last_update_error


DIAGNOSTIC_SENSORS = (
    DiagnosticDescription(
        key="last_successful_update",
        name="Last successful update",
        translation_key="last_successful_update",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda _coordinator, device: device.last_successful_update,
    ),
    DiagnosticDescription(
        key="connection_mode",
        name="Connection mode",
        translation_key="connection_mode",
        device_class=SensorDeviceClass.ENUM,
        options=[
            CONNECTION_MODE_CLOUD,
            CONNECTION_MODE_BLUETOOTH,
            CONNECTION_MODE_LOCAL_MQTT,
            CONNECTION_MODE_FIXTURE,
        ],
        value_fn=lambda coordinator, _device: coordinator.connection_mode,
    ),
    DiagnosticDescription(
        key="last_update_error",
        name="Last update error",
        translation_key="last_update_error",
        device_class=SensorDeviceClass.ENUM,
        options=["none", "authentication", "connection", "update"],
        value_fn=_last_update_error,
    ),
)


async def async_setup_entry(hass, config_entry, async_add_entities):
    coordinator = config_entry.runtime_data
    agua = coordinator.agua

    binders = []
    sensors = []
    for device in agua.devices:
        hybrid = "power_wood_set" in device.registers

        descriptions = [
            sensor
            for sensor in SENSORS
            if (sensor.hybrid_only and hybrid)
            or (sensor.hybrid_exclude and not hybrid)
            or (not sensor.hybrid_only and not sensor.hybrid_exclude)
        ]
        binders.append(
            (
                DescriptionBinder(device, descriptions),
                lambda description, device=device: AguaIOTHeatingSensor(
                    coordinator, device, description
                ),
            )
        )
        sensors.append(AguaIOTEepromWritesSensor(coordinator, device))
        sensors.extend(
            AguaIOTDiagnosticSensor(coordinator, device, description)
            for description in DIAGNOSTIC_SENSORS
        )

    setup_bound_entities(
        config_entry, coordinator, async_add_entities, binders, entities=sensors
    )


class AguaIOTHeatingSensor(AguaIOTRegisterEntity, SensorEntity):
    """Sensor entity"""

    @property
    def native_value(self):
        """Return the state of the sensor."""
        if self.entity_description.raw_value:
            return self._device.get_register_value(self.entity_description.key)
        else:
            value = self._device.get_register_value_description(
                self.entity_description.key
            )
            # Do not return a description if the sensor expects a number
            if not self.entity_description.native_unit_of_measurement or isinstance(
                value, numbers.Number
            ):
                return value

    @property
    def extra_state_attributes(self):
        """Expose plain value as extra attribute when needed."""
        if (
            not self.entity_description.raw_value
            and self._device.get_register_value_options(self.entity_description.key)
        ):
            return {
                "raw_value": self._device.get_register_value(
                    self.entity_description.key
                ),
            }

    @property
    def options(self):
        if self.entity_description.device_class == SensorDeviceClass.ENUM:
            options = sorted(
                set(
                    self._device.get_register_value_options(
                        self.entity_description.key
                    ).values()
                )
            )
            cur_value = self._device.get_register_value_description(
                self.entity_description.key
            )
            if cur_value is not None and cur_value not in options:
                options.append(cur_value)

            return options


class AguaIOTEepromWritesSensor(AguaIOTDeviceEntity, SensorEntity):
    """Diagnostic sensor for EEPROM writes on the current local day."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:memory"
    _attr_native_unit_of_measurement = "writes"
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def unique_id(self):
        return f"{self._device.id_device}_eeprom_writes_per_day"

    @property
    def name(self):
        return "EEPROM Writes (today)"

    @property
    def native_value(self):
        return self.coordinator.eeprom_writes_per_day.get(str(self._device.id_device))


class AguaIOTDiagnosticSensor(AguaIOTDeviceEntity, SensorEntity):
    """Show retained diagnostics even when the stove cannot be polled."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, device, description: DiagnosticDescription):
        super().__init__(coordinator, device)
        self.entity_description = description

    @property
    def available(self) -> bool:
        return True

    @property
    def unique_id(self):
        return f"{self._device.id_device}_{self.entity_description.key}"

    @property
    def native_value(self):
        return self.entity_description.value_fn(self.coordinator, self._device)
