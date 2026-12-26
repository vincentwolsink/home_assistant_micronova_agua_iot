"""Verify stove availability and diagnostic readings after partial failures."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from homeassistant.const import EntityCategory

from tests.helpers import (
    AguaIOTConnectionError,
    AguaIOTUnauthorized,
    build_device_without_values,
    load_component_module,
)

component = load_component_module("aguaiot")
const = load_component_module("const")
sensor = load_component_module("sensor")

REGISTER_MAP = {"temp_air_get": {"offset": 1, "mask": 65535, "formula": "#"}}


def make_stoves(aguaiot_mock):
    first = build_device_without_values(aguaiot_mock, "first", REGISTER_MAP)
    second = build_device_without_values(aguaiot_mock, "second", REGISTER_MAP)
    aguaiot_mock.devices = [first, second]
    return first, second


def make_sensors(device):
    coordinator = SimpleNamespace(
        failure_threshold=2,
        last_update_success=True,
        connection_mode=const.CONNECTION_MODE_LOCAL_MQTT,
    )
    temperature = sensor.AguaIOTHeatingSensor(
        coordinator,
        device,
        next(
            description
            for description in const.SENSORS
            if description.key == "temp_air_get"
        ),
    )
    diagnostics = {
        description.key: sensor.AguaIOTDiagnosticSensor(
            coordinator, device, description
        )
        for description in sensor.DIAGNOSTIC_SENSORS
    }
    return temperature, diagnostics


@pytest.mark.asyncio
async def test_partial_outage_keeps_other_stove_available(aguaiot_mock, monkeypatch):
    first, second = make_stoves(aguaiot_mock)
    first_sensor, diagnostics = make_sensors(first)
    second_sensor, _ = make_sensors(second)
    initial = datetime(2026, 12, 1, tzinfo=UTC)
    clock = Mock()
    clock.now.return_value = initial
    monkeypatch.setattr(component, "datetime", clock)
    first_offline = False
    second_temp = 20

    async def read(device):
        if device is first and first_offline:
            raise AguaIOTConnectionError("synthetic connection failure")
        return {1: 19 if device is first else second_temp}

    aguaiot_mock._fetch_device_information = read
    await aguaiot_mock.update()
    assert first_sensor.available
    assert diagnostics["last_successful_update"].native_value == initial

    first_offline = True
    second_temp = 22
    clock.now.return_value = initial + timedelta(minutes=1)
    await aguaiot_mock.update()
    assert first_sensor.available
    assert first_sensor.native_value == 19
    assert second_sensor.native_value == 22

    second_temp = 23
    clock.now.return_value = initial + timedelta(minutes=2)
    await aguaiot_mock.update()
    assert not first_sensor.available
    assert second_sensor.available
    assert second_sensor.native_value == 23
    assert diagnostics["last_successful_update"].native_value == initial
    assert diagnostics["last_update_error"].native_value == "connection"

    first_sensor.coordinator.last_update_success = False
    assert all(entity.available for entity in diagnostics.values())
    assert all(
        entity.entity_category is EntityCategory.DIAGNOSTIC
        for entity in diagnostics.values()
    )
    assert (
        diagnostics["connection_mode"].native_value == const.CONNECTION_MODE_LOCAL_MQTT
    )

    first_offline = False
    first_sensor.coordinator.last_update_success = True
    clock.now.return_value = initial + timedelta(minutes=3)
    await aguaiot_mock.update()
    assert first_sensor.available
    assert diagnostics["last_successful_update"].native_value == clock.now.return_value
    assert diagnostics["last_update_error"].native_value == "none"


@pytest.mark.asyncio
async def test_stove_that_has_never_responded_is_unavailable(aguaiot_mock):
    first, second = make_stoves(aguaiot_mock)
    first_sensor, diagnostics = make_sensors(first)
    second_sensor, _ = make_sensors(second)

    async def read(device):
        if device is first:
            raise AguaIOTConnectionError("synthetic connection failure")
        return {1: 20}

    aguaiot_mock._fetch_device_information = read
    await aguaiot_mock.update()
    assert not first_sensor.available
    assert second_sensor.available
    assert diagnostics["last_successful_update"].native_value is None


@pytest.mark.asyncio
async def test_account_authentication_failure_reaches_coordinator(aguaiot_mock):
    first, _second = make_stoves(aguaiot_mock)
    aguaiot_mock._fetch_device_information = AsyncMock(
        side_effect=AguaIOTUnauthorized("synthetic authentication failure")
    )

    with pytest.raises(AguaIOTUnauthorized):
        await aguaiot_mock.update()

    aguaiot_mock._fetch_device_information.assert_awaited_once_with(first)
    assert first.last_update_error == "authentication"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "invalid_reading", [{}, {2: 42}, {1: component.READING_ERROR_VALUE}]
)
async def test_empty_or_unreadable_data_does_not_replace_last_reading(
    aguaiot_mock, invalid_reading
):
    first, second = make_stoves(aguaiot_mock)
    aguaiot_mock._fetch_device_information = AsyncMock(
        side_effect=[
            {1: 19},
            {1: 20},
            invalid_reading,
            {1: 21},
        ]
    )
    await aguaiot_mock.update()
    saved_timestamp = first.last_successful_update

    await aguaiot_mock.update()

    assert first.get_register_value("temp_air_get") == 19
    assert first.last_successful_update == saved_timestamp
    assert first.last_update_error == "update"
    assert second.get_register_value("temp_air_get") == 21


def test_account_authentication_diagnostic_applies_to_every_stove(aguaiot_mock):
    from homeassistant.exceptions import ConfigEntryAuthFailed

    first, second = make_stoves(aguaiot_mock)
    for device in (first, second):
        entity, diagnostics = make_sensors(device)
        entity.coordinator.last_exception = ConfigEntryAuthFailed()
        entity.coordinator.last_update_success = False
        assert diagnostics["last_update_error"].native_value == "authentication"

        entity.coordinator.last_update_success = True
        assert diagnostics["last_update_error"].native_value == "none"
