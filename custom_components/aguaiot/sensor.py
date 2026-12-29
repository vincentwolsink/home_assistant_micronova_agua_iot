import numbers
from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import EntityCategory
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
)
from homeassistant.util import dt

from .const import CLOCK_REGISTERS, DOMAIN, SENSORS
from .entity_binding import setup_bound_entities
from .registers import DescriptionBinder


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
        if all(key in device.registers for key in CLOCK_REGISTERS):
            sensors.append(AguaIOTClockSensor(coordinator, device))

    setup_bound_entities(
        config_entry, coordinator, async_add_entities, binders, entities=sensors
    )


class AguaIOTHeatingSensor(CoordinatorEntity, SensorEntity):
    """Sensor entity"""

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


class AguaIOTEepromWritesSensor(CoordinatorEntity, SensorEntity):
    """Diagnostic sensor for EEPROM writes on the current local day."""

    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:memory"
    _attr_native_unit_of_measurement = "writes"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, device):
        super().__init__(coordinator)
        self._device = device

    @property
    def unique_id(self):
        return f"{self._device.id_device}_eeprom_writes_per_day"

    @property
    def name(self):
        return "EEPROM Writes (today)"

    @property
    def device_info(self):
        return DeviceInfo(
            identifiers={(DOMAIN, self._device.id_device)},
            name=self._device.name,
            manufacturer="Micronova",
            model=self._device.name_product,
        )

    @property
    def native_value(self):
        return self.coordinator.eeprom_writes_per_day.get(str(self._device.id_device))


class AguaIOTClockSensor(CoordinatorEntity, SensorEntity):
    """Date and time of the stove clock, read from the clock registers.

    The stove has no time zone; its clock is read as local time of Home
    Assistant, the same time the Sync Clock button writes.
    """

    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:clock-outline"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator, device):
        super().__init__(coordinator)
        self._device = device

    @property
    def unique_id(self):
        return f"{self._device.id_device}_stove_clock"

    @property
    def name(self):
        return "Stove Clock"

    @property
    def device_info(self):
        return DeviceInfo(
            identifiers={(DOMAIN, self._device.id_device)},
            name=self._device.name,
            manufacturer="Micronova",
            model=self._device.name_product,
        )

    def _stove_time(self):
        values = []
        for key in CLOCK_REGISTERS:
            value = self._device.get_register_value(key)
            if value is None:
                return None
            try:
                values.append(int(value))
            except (TypeError, ValueError):
                return None
        hour, minute, day, month, year = values
        try:
            naive = datetime(year, month, day, hour, minute)
        except ValueError:
            return None
        # A wall time in the repeated hour after the DST change exists twice.
        # Take the occurrence closest to the time the registers were read.
        tz = dt.get_default_time_zone()
        read = self._read_time().timestamp()
        return min(
            (naive.replace(tzinfo=tz, fold=fold) for fold in (0, 1)),
            key=lambda value: abs(value.timestamp() - read),
        )

    def _read_time(self):
        """Time the registers were read, so a stale reading shows no drift."""
        if self._device.read_time is None:
            return dt.now()
        return datetime.fromtimestamp(
            self._device.read_time, dt.get_default_time_zone()
        )

    @property
    def native_value(self):
        return self._stove_time()

    @property
    def extra_state_attributes(self):
        """Difference to the time of the read, in whole minutes."""
        stove = self._stove_time()
        if stove is None:
            return None
        # The stove clock has no seconds, compare at minute precision.
        read = self._read_time().replace(second=0, microsecond=0)
        return {"offset_minutes": round((stove.timestamp() - read.timestamp()) / 60)}
