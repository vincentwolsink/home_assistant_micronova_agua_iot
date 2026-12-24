"""Test the alarm reset, pellet load and clock sync buttons."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from tests.helpers import (
    build_device_from_fixture,
    build_device_without_values,
    load_component_module,
    make_pellet_register_map,
)

pytest.importorskip(
    "homeassistant.components.button", reason="homeassistant is required"
)

button = load_component_module("button")
const = load_component_module("const")


def make_register_map(status):
    """Return a register map with the alarm reset group sharing the status offset."""
    register = {
        "offset": 33,
        "mask": 255,
        "formula": "#",
        "formula_inverse": "#",
        "set_min": 0,
        "set_max": 13,
        "value_raw": str(status),
        "value": status,
    }
    return {
        "status_get": {**register, "reg_key": "status_get"},
        "allarm_reset_enable": {
            **register,
            "reg_key": "allarm_reset_enable",
            "reg_type": "ENABLE",
            "enable_val": [{"value": 12}, {"value": 13}],
        },
        "allarm_reset_set": {**register, "reg_key": "allarm_reset_set"},
    }


def make_clock_register_map(include_all=True):
    """Return a register map with the registers used to sync the clock."""
    register = {
        "offset": 1,
        "mask": 255,
        "formula": "#",
        "formula_inverse": "#",
        "set_min": 0,
        "set_max": 255,
        "value_raw": "1",
        "value": 1,
    }
    keys = const.CLOCK_REGISTERS if include_all else const.CLOCK_REGISTERS[:-1]
    return {key: {**register, "reg_key": key} for key in keys}


def make_button(device):
    coordinator = MagicMock()
    coordinator.last_update_success = True
    coordinator.async_request_refresh = AsyncMock()
    return button.AguaIOTHeatingButton(coordinator, device, const.BUTTONS[0])


def make_clock_button(device):
    coordinator = MagicMock()
    coordinator.last_update_success = True
    coordinator.async_request_refresh = AsyncMock()
    return button.AguaIOTClockSyncButton(coordinator, device, const.BUTTONS[2])


class TestAlarmResetButton:
    @pytest.mark.parametrize("status", [12, 13])
    def test_available_in_alarm(self, aguaiot_mock, status):
        device = build_device_from_fixture(
            aguaiot_mock, "test", make_register_map(status)
        )
        assert make_button(device).available is True

    @pytest.mark.parametrize("status", [0, 3, 7, 9])
    def test_unavailable_without_alarm(self, aguaiot_mock, status):
        device = build_device_from_fixture(
            aguaiot_mock, "test", make_register_map(status)
        )
        assert make_button(device).available is False

    def test_unavailable_without_device_data(self, aguaiot_mock):
        device = build_device_without_values(
            aguaiot_mock, "test", make_register_map(12)
        )
        assert make_button(device).available is False

    @pytest.mark.asyncio
    async def test_press_writes_zero(self, aguaiot_mock):
        device = build_device_from_fixture(aguaiot_mock, "test", make_register_map(12))
        device.set_register_value = AsyncMock()
        entity = make_button(device)

        await entity.async_press()

        device.set_register_value.assert_awaited_once_with("allarm_reset_set", 0)
        entity.coordinator.async_request_refresh.assert_awaited_once()


@pytest.mark.asyncio
async def test_pellet_load_buttons(aguaiot_mock):
    device = build_device_from_fixture(
        aguaiot_mock, "test", make_pellet_register_map(0)
    )
    coordinator = MagicMock(pellet_loads={}, pellet_load_duration={})
    coordinator.last_update_success = True
    coordinator.async_request_refresh = AsyncMock()
    coordinator.agua.devices = [device]
    add_entities = MagicMock()

    await button.async_setup_entry(
        MagicMock(), MagicMock(runtime_data=coordinator), add_entities
    )

    load, stop = add_entities.call_args.args[0]
    assert type(load) is button.AguaIOTPelletLoadButton
    assert type(stop) is button.AguaIOTPelletStopButton
    assert load.unique_id != stop.unique_id
    assert load.available is stop.available is True

    pellet_load = coordinator.pellet_loads[device.id_device]
    pellet_load.async_start = AsyncMock()
    pellet_load.async_stop = AsyncMock()

    await load.async_press()
    pellet_load.async_start.assert_awaited_once_with(const.PELLET_LOAD_DEFAULT_DURATION)
    pellet_load.async_stop.assert_not_awaited()

    coordinator.pellet_load_duration[device.id_device] = 30
    await load.async_press()
    pellet_load.async_start.assert_awaited_with(30)

    await stop.async_press()
    pellet_load.async_stop.assert_awaited_once_with()
    assert coordinator.async_request_refresh.await_count == 3


class TestClockSyncButton:
    @pytest.mark.asyncio
    async def test_added_when_clock_registers_are_available(self, aguaiot_mock):
        device = build_device_from_fixture(
            aguaiot_mock, "test", make_clock_register_map()
        )
        coordinator = MagicMock()
        coordinator.agua.devices = [device]
        config_entry = MagicMock(runtime_data=coordinator)
        add_entities = MagicMock()

        await button.async_setup_entry(MagicMock(), config_entry, add_entities)

        entities = add_entities.call_args.args[0]
        assert len(entities) == 1
        assert isinstance(entities[0], button.AguaIOTClockSyncButton)

    @pytest.mark.asyncio
    async def test_not_added_when_clock_registers_are_missing(self, aguaiot_mock):
        device = build_device_from_fixture(
            aguaiot_mock, "test", make_clock_register_map(include_all=False)
        )
        coordinator = MagicMock()
        coordinator.agua.devices = [device]
        config_entry = MagicMock(runtime_data=coordinator)
        add_entities = MagicMock()

        await button.async_setup_entry(MagicMock(), config_entry, add_entities)

        assert add_entities.call_args.args[0] == []

    @pytest.mark.asyncio
    async def test_press_synchronizes_clock(self, aguaiot_mock, monkeypatch):
        device = build_device_from_fixture(
            aguaiot_mock, "test", make_clock_register_map()
        )
        now = datetime(2026, 11, 14, 13, 45, tzinfo=UTC)
        sync_clock = AsyncMock()
        device.sync_clock = sync_clock
        monkeypatch.setattr(button.dt, "now", lambda: now)
        entity = make_clock_button(device)

        await entity.async_press()

        sync_clock.assert_awaited_once_with(now)
        entity.coordinator.async_request_refresh.assert_awaited_once()
