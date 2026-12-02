"""The setpoint register stays known when its value is unread or 0 (#366)."""

import copy
import json
import os
from unittest.mock import AsyncMock, MagicMock

import pytest

from tests.conftest import FIXTURES_DIR
from tests.helpers import build_device_from_fixture, load_component_module

pytest.importorskip(
    "homeassistant.components.climate", reason="homeassistant is required"
)

from homeassistant.exceptions import HomeAssistantError  # noqa: E402

climate = load_component_module("climate")


def load_fixture(name):
    with open(os.path.join(FIXTURES_DIR, f"{name}.json")) as f:
        return json.load(f)


def set_value(register_map, key, value):
    register_map[key]["value_raw"] = None if value is None else str(value)
    register_map[key]["value"] = value


def make_coordinator(device):
    coordinator = MagicMock()
    coordinator.last_update_success = True
    coordinator.agua.devices = [device]
    coordinator.async_request_refresh = AsyncMock()
    return coordinator


def water_entity(aguaiot_mock, register_map):
    device = build_device_from_fixture(aguaiot_mock, "nobis_water", register_map)
    return climate.AguaIOTWaterDevice(make_coordinator(device), device, MagicMock())


def air_entity(aguaiot_mock, fixture, register_map):
    device = build_device_from_fixture(aguaiot_mock, fixture, register_map)
    return climate.AguaIOTAirDevice(make_coordinator(device), device)


@pytest.fixture
def nobis_water():
    return copy.deepcopy(load_fixture("nobis_water"))


@pytest.fixture
def ravelli():
    return copy.deepcopy(load_fixture("ravelli"))


class TestWaterSetpoint:
    def test_fixture_as_is(self, aguaiot_mock, nobis_water):
        entity = water_entity(aguaiot_mock, nobis_water)
        assert entity._temperature_set_key == "temp_h2o_set"
        assert (entity.min_temp, entity.max_temp) == (50, 75)
        assert entity.native_target_temperature == 60

    @pytest.mark.parametrize("value", [None, 0])
    def test_setpoint_unread_or_zero(self, aguaiot_mock, nobis_water, value):
        set_value(nobis_water, "temp_h2o_set", value)
        entity = water_entity(aguaiot_mock, nobis_water)
        assert entity._temperature_set_key == "temp_h2o_set"
        assert (entity.min_temp, entity.max_temp) == (50, 75)
        assert entity.target_temperature_step == 1

    @pytest.mark.asyncio
    async def test_set_temperature_with_unread_setpoint(
        self, aguaiot_mock, nobis_water
    ):
        set_value(nobis_water, "temp_h2o_set", None)
        entity = water_entity(aguaiot_mock, nobis_water)
        entity._device.set_register_value = AsyncMock()
        await entity.async_set_temperature(temperature=60)
        entity._device.set_register_value.assert_awaited_once_with("temp_h2o_set", 60)

    def test_cold_flow_is_reported_and_keeps_target(self, aguaiot_mock, nobis_water):
        set_value(nobis_water, "temp_h2o_mandata_get", 0)
        entity = water_entity(aguaiot_mock, nobis_water)
        assert entity.native_current_temperature == 0
        assert entity.native_target_temperature == 60


class TestAirSetpoint:
    def test_unused_variant_reading_zero_is_not_chosen(self, aguaiot_mock, ravelli):
        entity = air_entity(aguaiot_mock, "ravelli", ravelli)
        assert entity._temperature_set_key == "temp_air_set"

    def test_valued_variant_preferred_over_unread(self, aguaiot_mock, ravelli):
        # The palm setpoint is disabled on this stove, enable it.
        ravelli["temp_air_palm_enable"]["enable_val"] = [{"value": 31}]
        set_value(ravelli, "temp_air_set", None)
        set_value(ravelli, "temp_air_palm_set", 21)
        entity = air_entity(aguaiot_mock, "ravelli", ravelli)
        assert entity._temperature_set_key == "temp_air_palm_set"

    def test_setpoint_unread(self, aguaiot_mock, ravelli):
        set_value(ravelli, "temp_air_set", None)
        entity = air_entity(aguaiot_mock, "ravelli", ravelli)
        assert entity._temperature_set_key == "temp_air_set"
        assert entity.min_temp is not None
        assert entity.max_temp is not None


@pytest.mark.asyncio
async def test_set_temperature_without_setpoint_register(aguaiot_mock, nobis_water):
    for key in [k for k in nobis_water if k.startswith("temp_h2o")]:
        del nobis_water[key]
    entity = water_entity(aguaiot_mock, nobis_water)
    assert entity._temperature_set_key is None
    assert entity.target_temperature_step == 1
    with pytest.raises(HomeAssistantError):
        await entity.async_set_temperature(temperature=60)
