"""Test the sanitary hot water sensor of Laminox Idro stoves.

On these stoves the ext_therm_get register (offset 31, mask 96) reads
2 while hot water is drawn from the tap, and 1 while the boiler is only
heating. Only the first must turn the sensor on.
"""

import copy
import json
import os

import pytest

from tests.conftest import FIXTURES_DIR
from tests.helpers import build_device_from_fixture, load_component_module

pytest.importorskip(
    "homeassistant.components.binary_sensor", reason="homeassistant is required"
)

binary_sensor = load_component_module("binary_sensor")
const = load_component_module("const")


def load_register_map(name):
    with open(os.path.join(FIXTURES_DIR, f"{name}.json")) as f:
        return json.load(f)


def sanitary_description():
    return next(d for d in const.BINARY_SENSORS if d.key == "ext_therm_get")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # Masked raw values as read from the stove.
        (0, False),  # idle
        (32, False),  # boiler heating, no tap open
        (64, True),  # hot water drawn from the tap
        (96, True),
    ],
)
def test_sanitary_state(aguaiot_mock, raw, expected):
    register_map = copy.deepcopy(load_register_map("laminox_idro"))
    register_map["ext_therm_get"]["value_raw"] = str(raw)
    device = build_device_from_fixture(aguaiot_mock, "laminox_idro", register_map)
    entity = binary_sensor.AguaIOTHeatingBinarySensor(
        None, device, sanitary_description()
    )
    assert entity.is_on is expected


def test_sanitary_requires_sanitary_setpoint():
    description = sanitary_description()
    assert description.requires == "temp_water_san_set"
