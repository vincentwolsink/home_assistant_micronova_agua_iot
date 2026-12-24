"""Test the alarm reset, pellet load and clock sync buttons."""

import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from tests.helpers import (
    build_device_from_fixture,
    build_device_without_values,
    load_component_module,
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


def make_pellet_register_map(status):
    """Return a register map with the pellet load group of a Jolly Mec Botero 2."""
    status_register = make_register_map(status)["status_get"]
    register = {**status_register, "offset": 40, "set_max": 100, "is_hex": False}
    register.update({"value_raw": "0", "value": 0})
    return {
        "status_get": status_register,
        "load_pellet_enable": {
            **status_register,
            "reg_key": "load_pellet_enable",
            "reg_type": "ENABLE",
            "enable_val": [{"value": 0}],
        },
        "load_pellet_get": {**register, "reg_key": "load_pellet_get"},
        "load_pellet_set": {**register, "reg_key": "load_pellet_set"},
        "stpr_set": {**register, "reg_key": "stpr_set", "offset": 24, "set_max": 237},
        "toutp_set": {
            **register,
            "reg_key": "toutp_set",
            "offset": 46,
            "set_max": 255,
        },
    }


def make_pellet_button(aguaiot_mock, status, durations=None):
    device = build_device_from_fixture(
        aguaiot_mock, "test", make_pellet_register_map(status)
    )
    device.update = AsyncMock()
    device.set_register_values = AsyncMock()
    device.set_register_value = AsyncMock()
    coordinator = MagicMock()
    coordinator.last_update_success = True
    coordinator.async_request_refresh = AsyncMock()
    coordinator.pellet_load_lock = asyncio.Lock()
    coordinator.pellet_load_duration = (
        {} if durations is None else {device.id_device: durations}
    )
    entity = button.AguaIOTPelletLoadButton(coordinator, device, const.BUTTONS[1])
    entity.hass = MagicMock()
    # Do not run the background task
    coordinator.config_entry.async_create_background_task = MagicMock(
        side_effect=lambda hass, coro, name: coro.close()
    )
    return entity


@pytest.fixture
def no_sleep(monkeypatch):
    sleep = AsyncMock()
    monkeypatch.setattr(button.asyncio, "sleep", sleep)
    return sleep


class TestPelletLoadButton:
    @pytest.mark.parametrize(
        ("status", "available"), [(0, True), (1, False), (6, False), (12, False)]
    )
    def test_only_available_while_off(self, aguaiot_mock, status, available):
        assert make_pellet_button(aguaiot_mock, status).available is available

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("duration", "written"),
        [(None, const.PELLET_LOAD_DEFAULT_DURATION), (30, 30), (200, 200), (250, 200)],
    )
    async def test_press_writes_duration(
        self, aguaiot_mock, no_sleep, duration, written
    ):
        entity = make_pellet_button(aguaiot_mock, 0, duration)

        await entity.async_press()

        entity._device.update.assert_awaited_once()
        entity._device.set_register_values.assert_awaited_once_with(
            {"toutp_set": written, "load_pellet_set": written},
            max_values={"load_pellet_set": 200},
        )
        entity._device.set_register_value.assert_awaited_once_with("stpr_set", 237)
        entity.coordinator.async_request_refresh.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_press_refused_when_stove_was_started(self, aguaiot_mock):
        entity = make_pellet_button(aguaiot_mock, 0)
        entity._device.update.side_effect = lambda: setattr(
            entity._device, "get_register_enabled", lambda key: False
        )

        with pytest.raises(button.HomeAssistantError, match="while it is off"):
            await entity.async_press()

        entity._device.set_register_values.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_values_reach_the_stove(self, aguaiot_mock, no_sleep):
        entity = make_pellet_button(aguaiot_mock, 0, 200)
        del entity._device.set_register_values
        del entity._device.set_register_value
        aguaiot_mock._request_writing = AsyncMock()

        await entity.async_press()

        assert [c.args[1] for c in aguaiot_mock._request_writing.await_args_list] == [
            {"toutp_set": 200, "load_pellet_set": 200},
            {"stpr_set": 237},
        ]

    @pytest.mark.asyncio
    async def test_auger_is_stopped_when_the_stove_does_not(
        self, aguaiot_mock, no_sleep
    ):
        entity = make_pellet_button(aguaiot_mock, 0)
        values = iter([237, 0])
        entity._device.get_register_value = lambda key: next(values)
        entity._device.get_register_enabled = lambda key: True

        await entity._async_stop_auger(33)

        entity._device.set_register_value.assert_awaited_once_with("stpr_set", 0)

    @pytest.mark.asyncio
    async def test_stop_leaves_a_started_stove_alone(self, aguaiot_mock, no_sleep):
        entity = make_pellet_button(aguaiot_mock, 1)

        await entity._async_stop_auger(33)

        entity._device.set_register_value.assert_not_awaited()


class TestPelletStopButton:
    def make(self, aguaiot_mock, status):
        load = make_pellet_button(aguaiot_mock, status)
        return button.AguaIOTPelletStopButton(
            load.coordinator, load._device, const.PELLET_LOAD_STOP, "load_pellet_set"
        )

    @pytest.mark.asyncio
    async def test_press_clears_the_load(self, aguaiot_mock):
        entity = self.make(aguaiot_mock, 0)

        assert entity.available is True
        await entity.async_press()

        entity._device.set_register_values.assert_awaited_once_with(
            {"stpr_set": 0, "toutp_set": 0, "load_pellet_set": 0}
        )

    @pytest.mark.asyncio
    async def test_press_refused_while_the_stove_is_on(self, aguaiot_mock):
        entity = self.make(aguaiot_mock, 1)

        assert entity.available is False
        with pytest.raises(button.HomeAssistantError, match="is not off"):
            await entity.async_press()

        entity._device.set_register_values.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_waits_for_a_starting_load(self, aguaiot_mock):
        """The write of stpr_set must not follow the stop."""
        entity = self.make(aguaiot_mock, 0)

        async with entity.coordinator.pellet_load_lock:
            press = asyncio.create_task(entity.async_press())
            await asyncio.sleep(0)
            entity._device.set_register_values.assert_not_awaited()
        await press

        entity._device.set_register_values.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_added_with_the_load_button(self, aguaiot_mock):
        device = build_device_from_fixture(
            aguaiot_mock, "test", make_pellet_register_map(0)
        )
        coordinator = MagicMock()
        coordinator.agua.devices = [device]
        add_entities = MagicMock()

        await button.async_setup_entry(
            MagicMock(), MagicMock(runtime_data=coordinator), add_entities
        )

        entities = add_entities.call_args.args[0]
        assert [type(entity) for entity in entities] == [
            button.AguaIOTPelletLoadButton,
            button.AguaIOTPelletStopButton,
        ]
        assert len({entity.unique_id for entity in entities}) == 2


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
