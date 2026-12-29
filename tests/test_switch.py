"""Test the switches, in particular those depending on the stove state."""

import copy
from unittest.mock import AsyncMock, MagicMock

import pytest

from tests.helpers import build_device_from_fixture, load_component_module

pytest.importorskip(
    "homeassistant.components.switch", reason="homeassistant is required"
)

switch = load_component_module("switch")

BOOKING_KEY = "prenota_off_set"
WOOD_WORKING = 13
ECO_STOP = 8


async def booking_switch(aguaiot_mock, fixture_data, status, value):
    """Set up the platform and return the Stop After Wood switch."""
    register_map = copy.deepcopy(fixture_data["nobis_hybrid"])
    for register in register_map.values():
        if register["offset"] == register_map["status_get"]["offset"]:
            register["value_raw"] = None if status is None else str(status)
    register_map[BOOKING_KEY]["value_raw"] = None if value is None else str(value)
    device = build_device_from_fixture(aguaiot_mock, "nobis_hybrid", register_map)

    coordinator = MagicMock()
    coordinator.last_update_success = True
    coordinator.async_request_refresh = AsyncMock()
    coordinator.agua.devices = [device]
    config_entry = MagicMock()
    config_entry.runtime_data = coordinator
    entities = []
    await switch.async_setup_entry(
        None, config_entry, lambda new, update=False: entities.extend(new)
    )
    return next(e for e in entities if e.entity_description.key == BOOKING_KEY)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "value", "available"),
    [
        (WOOD_WORKING, 0, True),
        (ECO_STOP, 0, False),
        (None, 0, False),
        (WOOD_WORKING, None, False),
    ],
)
async def test_booking_created_in_any_state_but_available_on_wood(
    aguaiot_mock, fixture_data, status, value, available
):
    entity = await booking_switch(aguaiot_mock, fixture_data, status, value)
    assert entity.available is available


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("value", "is_on"), [(0, False), (1, True), (255, False), (None, None)]
)
async def test_booking_is_on(aguaiot_mock, fixture_data, value, is_on):
    entity = await booking_switch(aguaiot_mock, fixture_data, WOOD_WORKING, value)
    assert entity.is_on is is_on


@pytest.mark.asyncio
async def test_booking_writes(aguaiot_mock, fixture_data, monkeypatch):
    entity = await booking_switch(aguaiot_mock, fixture_data, WOOD_WORKING, 0)
    write = AsyncMock()
    monkeypatch.setattr(entity._device, "set_register_value", write)
    await entity.async_turn_on()
    write.assert_awaited_with(BOOKING_KEY, 1)
    await entity.async_turn_off()
    write.assert_awaited_with(BOOKING_KEY, 0)
