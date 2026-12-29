"""Test the sensor that reads the stove clock."""

from datetime import datetime
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

import pytest

from tests.helpers import build_device_from_fixture, load_component_module

pytest.importorskip(
    "homeassistant.components.sensor", reason="homeassistant is required"
)

aguaiot_module = load_component_module("aguaiot")
const = load_component_module("const")
sensor = load_component_module("sensor")

TZ = ZoneInfo("Europe/Zurich")


def register_map(hour=13, minute=45, day=14, month=11, year=2026):
    values = dict(
        zip(const.CLOCK_REGISTERS, (hour, minute, day, month, year), strict=True)
    )
    registers = {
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
    # The stove stores the year as two digits, the register map adds 2000.
    registers["calendar_year_set"].update(
        formula="#+2000", formula_inverse="#-2000", value_raw=str(year - 2000)
    )
    return registers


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

    entity._device.read_time = now.timestamp()
    assert entity.extra_state_attributes == {"offset_minutes": 80}


@pytest.mark.parametrize(
    ("now", "offset"),
    [
        # 02:30 exists twice on 25 October 2026, first in CEST, then in CET.
        (datetime(2026, 10, 25, 0, 31, tzinfo=ZoneInfo("UTC")), -1),
        (datetime(2026, 10, 25, 1, 31, tzinfo=ZoneInfo("UTC")), -1),
    ],
)
def test_repeated_dst_hour_takes_closest_occurrence(aguaiot_mock, now, offset):
    entity = make_sensor(aguaiot_mock, hour=2, minute=30, day=25, month=10)

    entity._device.read_time = now.timestamp()
    assert entity.native_value.timestamp() == now.timestamp() - 60
    assert entity.extra_state_attributes == {"offset_minutes": offset}


@pytest.mark.parametrize("second", [0, 10, 45, 59])
def test_same_minute_has_no_offset(aguaiot_mock, second):
    entity = make_sensor(aguaiot_mock)
    now = datetime(2026, 11, 14, 13, 45, second, 500000, tzinfo=TZ)

    entity._device.read_time = now.timestamp()
    assert entity.extra_state_attributes == {"offset_minutes": 0}


def test_stale_reading_does_not_drift(aguaiot_mock):
    entity = make_sensor(aguaiot_mock)
    entity._device.read_time = datetime(2026, 11, 14, 13, 45, 20, tzinfo=TZ).timestamp()
    later = datetime(2026, 11, 14, 13, 55, tzinfo=TZ)

    with patch.object(sensor.dt, "now", return_value=later):
        assert entity.extra_state_attributes == {"offset_minutes": 0}


def test_read_time_is_set_on_read(aguaiot_mock):
    entity = make_sensor(aguaiot_mock)
    entity._device.read_time = None

    with patch.object(aguaiot_module.time, "time", return_value=1234.5):
        entity._device.apply_raw_data({})

    assert entity._device.read_time == 1234.5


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
