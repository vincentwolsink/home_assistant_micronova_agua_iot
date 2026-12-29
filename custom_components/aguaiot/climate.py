"""Support for Agua IOT heating devices."""

import dataclasses
import logging
import numbers
import re
from typing import Any

import voluptuous as vol
from homeassistant.components.climate import ClimateEntity
from homeassistant.components.climate.const import (
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import (
    ATTR_TEMPERATURE,
    PRECISION_HALVES,
    UnitOfTemperature,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_platform
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
)
from homeassistant.util import dt

from .aguaiot import AguaIOTError
from .const import (
    AIR_VARIANTS,
    CLIMATE_CANALIZATIONS,
    CONF_DEVICE_FIXES,
    CONF_FAN_MODES_FIX,
    DOMAIN,
    MODE_PELLETS,
    MODE_WOOD,
    STATUS_IDLE,
    STATUS_OFF,
    WATER_VARIANTS,
)
from .entity_binding import setup_bound_entities
from .registers import canonical_key

_LOGGER = logging.getLogger(__name__)


def _fan_mode_description(device, key):
    """Return the current fan mode of a register.

    Register formulas may produce a float (for example ``5.0``), while the
    fan modes list is built from integers. Normalize the value to an int so
    the current fan mode matches one of the entries in that list.
    """
    value = device.get_register_value(key)
    if value is None:
        return None
    try:
        value = int(value)
    except (TypeError, ValueError):
        pass
    options = device.get_register_value_options(key)
    return str(options.get(value, value))


def _fan_modes(device, key, include_described: bool = False) -> list[str]:
    """Return the fan modes of a register.

    The fan modes are the values within the register limits. Some register
    maps also describe a value outside those limits, such as 0 for off while
    the minimum is 1. These are only offered with include_described, as not
    every fan accepts them.
    """
    min_value = device.get_register_value_min(key)
    max_value = device.get_register_value_max(key)
    if min_value is None or max_value is None:
        # The device has not been read successfully (yet).
        return []

    options = device.get_register_value_options(key)
    values = set(range(int(min_value), int(max_value) + 1))
    if include_described:
        values.update(options)
    return [str(options.get(value, value)) for value in sorted(values)]


async def async_setup_entry(hass, config_entry, async_add_entities):
    coordinator = config_entry.runtime_data
    agua = coordinator.agua
    device_fixes = config_entry.options.get(CONF_DEVICE_FIXES) or {}
    fan_modes_fix = device_fixes.get(CONF_FAN_MODES_FIX, False)

    entities = []
    binders = []
    for device in agua.devices:
        stove = AguaIOTAirDevice(coordinator, device)
        entities.append(stove)

        if any(
            device.find_register(f"temp_{variant}_set") for variant in WATER_VARIANTS
        ):
            entities.append(AguaIOTWaterDevice(coordinator, device, stove))

        binders.append(
            (
                _CanalizationBinder(device),
                lambda description, device=device, stove=stove: (
                    AguaIOTCanalizationDevice(
                        coordinator,
                        device,
                        description,
                        stove,
                        fan_modes_fix=fan_modes_fix,
                    )
                ),
            )
        )

    setup_bound_entities(
        config_entry, coordinator, async_add_entities, binders, entities=entities
    )

    platform = entity_platform.async_get_current_platform()
    platform.async_register_entity_service(
        "sync_clock",
        {},
        "sync_clock",
    )
    platform.async_register_entity_service(
        "set_registers",
        {
            vol.Required("registers"): {
                cv.string: vol.Any(int, float, str),
            },
            vol.Optional("skip_unchanged", default=True): cv.boolean,
        },
        "set_registers",
    )


class _CanalizationBinder:
    """Bind the canalizations, also once an unread enable register is read.

    See ``DescriptionBinder`` in registers.py.
    """

    def __init__(self, device):
        self._device = device
        # The canalizations whose enable register is unread, None before the
        # first call. Once read, a canalization is not considered again.
        self._unread: set[str] | None = None

    @property
    def pending(self) -> bool:
        return bool(self._unread)

    def bind(self):
        unread: list[str] = []
        descriptions = _canalization_descriptions(
            self._device, unread, only=self._unread
        )
        self._unread = set(unread)
        return descriptions


def _canalization_descriptions(device, unread=None, only=None):
    """Return the canalization descriptions bound to the device registers.

    The description keys are matched against the canonical register keys, so
    naming variants (``vent_front2_set``, ``canalization_2dx_set``) are found
    as well. The entity keeps the real register key.

    Canalizations skipped because their enable register has not been read
    are added to the unread list, when given. With only, just the
    canalizations in it are considered.
    """
    descriptions = []
    bound = set()
    for canalization in CLIMATE_CANALIZATIONS:
        # Variant free registers first, so they win over their variants. Then
        # alphabetical, so the result does not depend on the register map order.
        for register in sorted(
            device.registers, key=lambda r: (canonical_key(r) != r.lower(), r.lower())
        ):
            canonical = canonical_key(register)
            match = re.match(canalization.key, canonical)
            # Two variants of the same register describe the same function.
            if not match or match.group(0) in bound:
                continue
            if only is not None and match.group(0) not in only:
                continue
            key = register if match.end() == len(canonical) else match.group(0)

            ids = match.groupdict()
            if canalization.key_enable:
                enable_key = canalization.key_enable.format_map(ids)
                # Enabled when any variant of the enable register is
                # (vent_front_enable or vent_front2_enable). Without an
                # enable register, the canalization is always enabled.
                enable_keys = device.register_aliases(enable_key) or [enable_key]
            else:
                enable_keys = [key]
            if not any(device.get_register_enabled(k) for k in enable_keys):
                if unread is not None and any(
                    device.get_register_enable_unread(k) for k in enable_keys
                ):
                    unread.append(match.group(0))
                continue

            bound.add(match.group(0))
            fields = {"key": key}
            for field in ("name", "key_temp_set", "key_temp_get", "key_vent_set"):
                if value := getattr(canalization, field):
                    fields[field] = value.format_map(ids)
            descriptions.append(dataclasses.replace(canalization, **fields))
    if unread is not None:
        # A canalization bound through another variant is not unread.
        unread[:] = list(dict.fromkeys(g for g in unread if g not in bound))
    return descriptions


class AguaIOTClimateDevice(CoordinatorEntity, ClimateEntity):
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
    def native_temperature_unit(self):
        """Return the unit of measurement."""
        return UnitOfTemperature.CELSIUS

    @property
    def precision(self):
        """Return the precision of the system."""
        return PRECISION_HALVES

    def _temperature_register_key(self, variants, suffix):
        """Return the first usable temperature register key for the variants.

        The register values are not available until the device has been read
        successfully, so this is looked up on every access instead of once
        during initialization.

        A variant reporting a value is preferred, because stoves may have an
        unused variant that reads 0. A register whose value is unread or 0 is
        still the right one when no variant reports a value, so a second pass
        over all variants accepts any enabled register. Otherwise a setpoint
        that reads 0 could not be changed, and a measured 0 would be unknown.
        """
        for has_value in (True, False):
            for variant in variants:
                key = self._device.find_register(
                    f"temp_{variant}_{suffix}", enabled=True, has_value=has_value
                )
                if key:
                    return key
        return None

    def _target_temperature(self, key):
        """Return the setpoint of a register, or None if there is none."""
        if key:
            return self._device.get_register_value(key)
        return None

    def _temperature_step(self, key):
        """Return the setpoint step of a register."""
        if key:
            return self._device.get_register(key).get("step", 1)
        return 1

    async def _set_temperature(self, key, temperature):
        """Write a setpoint, failing cleanly when there is no register."""
        if not key:
            raise HomeAssistantError(
                "Failed to set temperature: no setpoint register available"
            )
        try:
            await self._device.set_register_value(key, temperature)
            await self.coordinator.async_request_refresh()
        except (ValueError, AguaIOTError) as err:
            raise HomeAssistantError(f"Failed to set temperature: {err}") from err

    def _min_temperature(self, key):
        """Return the minimum temperature of a register."""
        return self._device.get_register_value_min(key)

    def _max_temperature(self, key):
        """Return the maximum temperature of a register."""
        return self._device.get_register_value_max(key)

    async def set_registers(
        self, registers: dict[str, Any], skip_unchanged: bool = True
    ) -> None:
        """Write multiple stove registers in a single batch command."""
        if not registers:
            return
        normalized = {
            str(key).strip().lower(): value for key, value in registers.items()
        }
        try:
            written = await self._device.set_register_values(
                normalized,
                allow_described=True,
                skip_unchanged=skip_unchanged,
            )
            if written:
                await self.coordinator.async_request_refresh()
        except (ValueError, AguaIOTError) as err:
            raise HomeAssistantError(f"Failed to set registers: {err}") from err


class AguaIOTAirDevice(AguaIOTClimateDevice):
    """Representation of an Agua IOT heating device."""

    _attr_has_entity_name = True
    _attr_name = None

    def __init__(self, coordinator, device):
        """Initialize the thermostat."""
        super().__init__(coordinator)
        self._enable_turn_on_off_backwards_compatibility = False
        self._device = device
        self._hybrid = "power_wood_set" in device.registers

    @property
    def _temperature_get_key(self):
        """Return the register key holding the measured temperature."""
        return self._temperature_register_key(AIR_VARIANTS, "get")

    @property
    def _temperature_set_key(self):
        """Return the register key holding the target temperature."""
        return self._temperature_register_key(AIR_VARIANTS, "set")

    def _status_description_upper(self):
        """Return the current status description in a normalized uppercase form."""
        status_value = self._device.get_register_value("status_get")
        if status_value is None:
            return None

        description = self._device.get_register_value_description(
            key="status_get", language="ENG"
        )
        if description is None:
            return None

        return str(description).strip().upper()

    @property
    def unique_id(self):
        """Return a unique ID."""
        return self._device.id_device

    @property
    def supported_features(self):
        """Return the list of supported features."""
        features = (
            ClimateEntityFeature.TURN_ON
            | ClimateEntityFeature.TURN_OFF
            | ClimateEntityFeature.TARGET_TEMPERATURE
            | ClimateEntityFeature.FAN_MODE
        )
        if self._hybrid:
            features = features | ClimateEntityFeature.PRESET_MODE
        return features

    @property
    def hvac_action(self):
        """Return the current running hvac operation."""
        status_value = self._device.get_register_value("status_get")
        if status_value is not None:
            description = self._status_description_upper()
            if description in STATUS_IDLE:
                return HVACAction.IDLE
            elif status_value == 0 or description in STATUS_OFF:
                return HVACAction.OFF
            return HVACAction.HEATING

    @property
    def hvac_modes(self):
        """Return the list of available hvac operation modes."""
        return [HVACMode.HEAT, HVACMode.OFF]

    @property
    def hvac_mode(self):
        """Return hvac operation ie. heat, cool mode."""
        status_value = self._device.get_register_value("status_get")
        if status_value is not None:
            description = self._status_description_upper()
            if status_value == 0 or description in STATUS_OFF:
                return HVACMode.OFF
            return HVACMode.HEAT

    async def async_set_hvac_mode(self, hvac_mode):
        """Set new target hvac mode."""
        if hvac_mode == HVACMode.OFF:
            await self.async_turn_off()
        elif hvac_mode == HVACMode.HEAT:
            await self.async_turn_on()

    @property
    def hybrid_mode(self):
        return (
            MODE_WOOD
            if self._hybrid and self._device.get_register_enabled("real_power_wood_get")
            else MODE_PELLETS
        )

    @property
    def fan_mode(self):
        """Return fan mode."""
        power_register = (
            "power_wood_set" if self.hybrid_mode == MODE_WOOD else "power_set"
        )
        return _fan_mode_description(self._device, power_register)

    @property
    def fan_modes(self):
        """Return the list of available fan modes."""
        power_register = (
            "power_wood_set" if self.hybrid_mode == MODE_WOOD else "power_set"
        )
        return _fan_modes(self._device, power_register)

    @property
    def preset_modes(self):
        return [self.hybrid_mode]

    @property
    def preset_mode(self):
        return self.hybrid_mode

    async def async_set_preset_mode(self, preset_mode):
        # The stove will pick the correct mode.
        pass

    async def async_turn_off(self):
        """Turn device off."""
        try:
            await self._device.set_register_value_description(
                key="status_managed_get",
                value_description="OFF",
                value_fallback=170,
                language="ENG",
            )
            await self.coordinator.async_request_refresh()
        except AguaIOTError as err:
            raise HomeAssistantError(f"Failed to turn off device: {err}") from err

    async def async_turn_on(self):
        """Turn device on."""
        try:
            await self._device.set_register_value_description(
                key="status_managed_get",
                value_description="ON",
                value_fallback=85,
                language="ENG",
            )
            await self.coordinator.async_request_refresh()
        except AguaIOTError as err:
            raise HomeAssistantError(f"Failed to turn on device: {err}") from err

    async def async_set_fan_mode(self, fan_mode):
        """Set new target fan mode."""
        power_register = (
            "power_wood_set" if self.hybrid_mode == MODE_WOOD else "power_set"
        )
        try:
            await self._device.set_register_value_description(power_register, fan_mode)
            await self.coordinator.async_request_refresh()
        except AguaIOTError as err:
            raise HomeAssistantError(f"Failed to set fan mode: {err}") from err

    @property
    def min_temp(self):
        """Return the minimum temperature to set."""
        return self._min_temperature(self._temperature_set_key)

    @property
    def max_temp(self):
        """Return the maximum temperature to set."""
        return self._max_temperature(self._temperature_set_key)

    @property
    def native_current_temperature(self):
        """Return the current temperature."""
        if self._temperature_get_key:
            value = self._device.get_register_value_description(
                self._temperature_get_key
            )
            if isinstance(value, numbers.Number):
                return value

    @property
    def native_target_temperature(self):
        """Return the temperature we try to reach."""
        return self._target_temperature(self._temperature_set_key)

    async def async_set_temperature(self, **kwargs):
        """Set new target temperature."""
        temperature = kwargs.get(ATTR_TEMPERATURE)
        if temperature is None:
            return

        await self._set_temperature(self._temperature_set_key, temperature)

    @property
    def target_temperature_step(self):
        """Return the supported step of target temperature."""
        return self._temperature_step(self._temperature_set_key)

    async def sync_clock(self):
        try:
            await self._device.sync_clock(dt.now())
        except (ValueError, AguaIOTError) as err:
            raise HomeAssistantError(f"Failed to set value: {err}") from err


class AguaIOTWaterDevice(AguaIOTClimateDevice):
    """Representation of an Agua IOT heating device."""

    _attr_has_entity_name = True
    _attr_name = "Water"
    _attr_icon = "mdi:water"

    def __init__(self, coordinator, device, parent):
        """Initialize the thermostat."""
        super().__init__(coordinator)
        self._enable_turn_on_off_backwards_compatibility = False
        self._device = device
        self._parent = parent

    @property
    def _temperature_get_key(self):
        """Return the register key holding the measured temperature."""
        return self._temperature_register_key(WATER_VARIANTS, "get")

    @property
    def _temperature_set_key(self):
        """Return the register key holding the target temperature."""
        return self._temperature_register_key(WATER_VARIANTS, "set")

    @property
    def unique_id(self):
        return f"{self._device.id_device}_water"

    @property
    def supported_features(self):
        """Return the list of supported features."""
        features = (
            ClimateEntityFeature.TURN_ON
            | ClimateEntityFeature.TURN_OFF
            | ClimateEntityFeature.TARGET_TEMPERATURE
        )
        return features

    @property
    def hvac_action(self):
        return self._parent.hvac_action

    @property
    def hvac_modes(self):
        return self._parent.hvac_modes

    @property
    def hvac_mode(self):
        return self._parent.hvac_mode

    async def async_set_hvac_mode(self, hvac_mode):
        """Set new target hvac mode."""
        if hvac_mode == HVACMode.OFF:
            await self.async_turn_off()
        elif hvac_mode == HVACMode.HEAT:
            await self.async_turn_on()

    async def async_turn_off(self):
        """Turn device off."""
        try:
            await self._device.set_register_value_description(
                key="status_managed_get",
                value_description="OFF",
                value_fallback=170,
                language="ENG",
            )
            await self.coordinator.async_request_refresh()
        except AguaIOTError as err:
            raise HomeAssistantError(f"Failed to turn off device: {err}") from err

    async def async_turn_on(self):
        """Turn device on."""
        try:
            await self._device.set_register_value_description(
                key="status_managed_get",
                value_description="ON",
                value_fallback=85,
                language="ENG",
            )
            await self.coordinator.async_request_refresh()
        except AguaIOTError as err:
            raise HomeAssistantError(f"Failed to turn on device: {err}") from err

    @property
    def min_temp(self):
        """Return the minimum temperature to set."""
        return self._min_temperature(self._temperature_set_key)

    @property
    def max_temp(self):
        """Return the maximum temperature to set."""
        return self._max_temperature(self._temperature_set_key)

    @property
    def native_current_temperature(self):
        """Return the current temperature."""
        if self._temperature_get_key:
            value = self._device.get_register_value_description(
                self._temperature_get_key
            )
            if isinstance(value, numbers.Number):
                return value

    @property
    def native_target_temperature(self):
        """Return the temperature we try to reach."""
        return self._target_temperature(self._temperature_set_key)

    async def async_set_temperature(self, **kwargs):
        """Set new target temperature."""
        temperature = kwargs.get(ATTR_TEMPERATURE)
        if temperature is None:
            return

        await self._set_temperature(self._temperature_set_key, temperature)

    @property
    def target_temperature_step(self):
        """Return the supported step of target temperature."""
        return self._temperature_step(self._temperature_set_key)


class AguaIOTCanalizationDevice(AguaIOTClimateDevice):
    """Canalization device"""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator, device, description, parent, fan_modes_fix: bool = False
    ):
        super().__init__(coordinator)
        self._enable_turn_on_off_backwards_compatibility = False
        self._device = device
        self._parent = parent
        self._fan_modes_fix = fan_modes_fix
        self.entity_description = description
        self._vent_register = self._find_register(description.key_vent_set)
        self._fan_register = self._vent_register or description.key

    def _find_register(self, key, enabled=False):
        """Return the register for a description key, also as naming variant."""
        if not key:
            return None
        return self._device.find_register(key, enabled=enabled)

    @property
    def _temp_set_register(self):
        return self._find_register(self.entity_description.key_temp_set)

    @property
    def _temp_get_register(self):
        return self._find_register(self.entity_description.key_temp_get, enabled=True)

    @property
    def unique_id(self):
        return f"{self._device.id_device}_{self.entity_description.key}"

    @property
    def name(self):
        return self.entity_description.name

    @property
    def supported_features(self):
        features = ClimateEntityFeature.FAN_MODE
        if self._temp_set_register and self._device.get_register_enabled(
            self._temp_set_register
        ):
            features |= ClimateEntityFeature.TARGET_TEMPERATURE
        if self._vent_register:
            features |= ClimateEntityFeature.PRESET_MODE

        return features

    @property
    def fan_mode(self):
        """Return fan mode."""
        return _fan_mode_description(self._device, self._fan_register)

    @property
    def fan_modes(self):
        """Return the list of available fan modes."""
        return _fan_modes(
            self._device, self._fan_register, include_described=self._fan_modes_fix
        )

    async def async_set_fan_mode(self, fan_mode):
        """Set new target fan mode."""
        try:
            await self._device.set_register_value_description(
                self._fan_register, fan_mode, allow_described=self._fan_modes_fix
            )
            await self.coordinator.async_request_refresh()
        except AguaIOTError as err:
            raise HomeAssistantError(f"Failed to set fan mode: {err}") from err

    @property
    def preset_modes(self):
        return list(
            self._device.get_register_value_options(
                self.entity_description.key
            ).values()
        )

    @property
    def preset_mode(self):
        return self._device.get_register_value_description(self.entity_description.key)

    async def async_set_preset_mode(self, preset_mode):
        """Set new target preset mode."""
        try:
            await self._device.set_register_value_description(
                self.entity_description.key, preset_mode
            )
            await self.coordinator.async_request_refresh()
        except AguaIOTError as err:
            raise HomeAssistantError(f"Failed to set preset mode: {err}") from err

    @property
    def hvac_action(self):
        if self._device.get_register_value(self.entity_description.key):
            return self._parent.hvac_action
        return HVACAction.OFF

    @property
    def hvac_modes(self):
        if self._device.get_register_value(self.entity_description.key):
            return [self._parent.hvac_mode]
        return [HVACMode.OFF]

    @property
    def hvac_mode(self):
        if self._device.get_register_value(self.entity_description.key):
            return self._parent.hvac_mode
        return HVACMode.OFF

    async def async_set_hvac_mode(self, hvac_mode):
        pass

    @property
    def min_temp(self):
        """Return the minimum temperature to set."""
        if self._temp_set_register:
            return self._min_temperature(self._temp_set_register)
        return None

    @property
    def max_temp(self):
        """Return the maximum temperature to set."""
        if self._temp_set_register:
            return self._max_temperature(self._temp_set_register)
        return None

    @property
    def native_target_temperature(self):
        """Return the temperature we try to reach."""
        return self._target_temperature(self._temp_set_register)

    @property
    def native_current_temperature(self):
        """Return the current temperature."""
        if self._temp_get_register:
            value = self._device.get_register_value_description(self._temp_get_register)
            if isinstance(value, numbers.Number):
                return value

    async def async_set_temperature(self, **kwargs):
        """Set new target temperature."""
        temperature = kwargs.get(ATTR_TEMPERATURE)
        if temperature is None or not self._temp_set_register:
            return

        try:
            await self._device.set_register_value(self._temp_set_register, temperature)
            await self.coordinator.async_request_refresh()
        except (ValueError, AguaIOTError) as err:
            raise HomeAssistantError(f"Failed to set temperature: {err}") from err

    @property
    def target_temperature_step(self):
        """Return the supported step of target temperature."""
        if self._temp_set_register:
            return self._device.get_register(self._temp_set_register).get("step", 1)
