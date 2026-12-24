"""Test the pellet load duration number."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from tests.helpers import build_device_from_fixture, load_component_module

pytest.importorskip(
    "homeassistant.components.number", reason="homeassistant is required"
)

number = load_component_module("number")
const = load_component_module("const")


def make_duration(aguaiot_mock, last_value=None):
    device = build_device_from_fixture(
        aguaiot_mock,
        "test",
        {
            "load_pellet_set": {
                "reg_key": "load_pellet_set",
                "offset": 40,
                "mask": 255,
                "formula": "#",
                "formula_inverse": "#",
                "set_min": 0,
                "set_max": 100,
                "value_raw": "0",
                "value": 0,
            }
        },
    )
    device.set_register_value = AsyncMock()
    coordinator = MagicMock(pellet_load_duration={})
    entity = number.AguaIOTPelletLoadDuration(
        coordinator, device, const.PELLET_LOAD_DURATION
    )
    last = None if last_value is None else MagicMock(native_value=last_value)
    entity.async_get_last_number_data = AsyncMock(return_value=last)
    entity.async_write_ha_state = MagicMock()
    return entity


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("last_value", "expected"),
    [(None, const.PELLET_LOAD_DEFAULT_DURATION), (45.0, 45), (200.0, 100)],
)
async def test_restores_last_duration(aguaiot_mock, last_value, expected):
    entity = make_duration(aguaiot_mock, last_value)

    await entity.async_added_to_hass()

    assert entity.native_value == expected
    assert (entity.native_min_value, entity.native_max_value) == (1, 100)


@pytest.mark.asyncio
async def test_set_writes_nothing_to_the_stove(aguaiot_mock):
    entity = make_duration(aguaiot_mock)

    await entity.async_set_native_value(30.0)

    assert entity.native_value == 30
    assert entity.coordinator.pellet_load_duration == {entity._device.id_device: 30}
    entity._device.set_register_value.assert_not_awaited()
