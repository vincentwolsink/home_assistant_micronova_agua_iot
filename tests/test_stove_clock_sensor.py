"""Test the sensor that reads the stove clock."""

from datetime import datetime
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

import pytest

from tests.helpers import build_device_from_fixture, load_component_module

pytest.importorskip(
    "homeassistant.components.sensor", reason="homeassistant is required"
)

const = load_component_module("const")
sensor = load_component_module("sensor")

TZ = ZoneInfo("Europe/Zurich")


def register_map(hour=13, minute=45, day=14, month=11, year=2026):
    values = dict(
        zip(const.CLOCK_REGISTERS, (hour, minute, day, month, year), strict=True)
    )
    return {
        key: {
            "reg_key": key,
            "offset": offset,
            "mask": 65535,
            "formula": "#",
            "formula_inverse": "#",
            "value_raw": str(values[key]),
            "value": values[key],
        }
        for offset, key in enumerate(const.CLOCK_REGISTERS, start=1)
    }


def make_sensor(aguaiot_mock, **values):
    device = build_device_from_fixture(aguaiot_mock, "test", register_map(**values))
    coordinator = MagicMock(last_update_success=True)
    return sensor.AguaIOTClockSensor(coordinator, device)


@pytest.fixture(autouse=True)
def zurich():
    with patch.object(sensor.dt, "get_default_time_zone", return_value=TZ):
        yield


def test_value_is_stove_time(aguaiot_mock):
    entity = make_sensor(aguaiot_mock)

    assert entity.native_value == datetime(2026, 11, 14, 13, 45, tzinfo=TZ)
    assert entity.entity_category == const.EntityCategory.DIAGNOSTIC
    assert entity.unique_id == f"{entity._device.id_device}_stove_clock"


def test_offset_to_home_assistant_time(aguaiot_mock):
    entity = make_sensor(aguaiot_mock)
    now = datetime(2026, 11, 14, 12, 25, 10, tzinfo=TZ)

    with patch.object(sensor.dt, "now", return_value=now):
        assert entity.extra_state_attributes == {"offset_minutes": 80}


def test_invalid_date_has_no_value(aguaiot_mock):
    entity = make_sensor(aguaiot_mock, month=0)

    assert entity.native_value is None
    assert entity.extra_state_attributes is None


@pytest.mark.asyncio
async def test_added_only_with_clock_registers(aguaiot_mock):
    with_clock = build_device_from_fixture(aguaiot_mock, "a", register_map())
    without_clock = build_device_from_fixture(
        aguaiot_mock, "b", dict(list(register_map().items())[:2])
    )
    coordinator = MagicMock(last_update_success=True)
    coordinator.agua.devices = [with_clock, without_clock]
    coordinator.eeprom_writes_per_day = {}
    add_entities = MagicMock()

    await sensor.async_setup_entry(
        MagicMock(), MagicMock(runtime_data=coordinator), add_entities
    )

    clocks = [
        entity
        for entity in add_entities.call_args.args[0]
        if isinstance(entity, sensor.AguaIOTClockSensor)
    ]
    assert [entity._device for entity in clocks] == [with_clock]
