"""Comfort Clima of Nobis stoves (for example the Nobis Fi).

With Comfort Clima on, the stove switches off once the room reaches the set
temperature and starts again when it has dropped by the restart delta. The
cloud register map has an on/off register and two settings, which share the
on/off register as their enable register: the vendor app only shows the
settings while Comfort Clima is on.
"""

import copy
from unittest.mock import MagicMock

import pytest

from tests.helpers import build_device_from_fixture, load_component_module

pytest.importorskip(
    "homeassistant.components.switch", reason="homeassistant is required"
)
pytest.importorskip(
    "homeassistant.components.number", reason="homeassistant is required"
)

number = load_component_module("number")
switch = load_component_module("switch")

ON_OFF = [
    {"value": 0, "lang": "ENG", "description": "OFF"},
    {"value": 1, "lang": "ENG", "description": "ON"},
]


def register(key, reg_type, offset, set_min, set_max, value, **extra):
    return {
        "reg_key": key,
        "reg_type": reg_type,
        "offset": offset,
        "eeprom": True,
        "is_word": False,
        "mask": 65535 if reg_type == "SET" else 255,
        "formula": "#",
        "formula_inverse": "#",
        "set_min": set_min,
        "set_max": set_max,
        "step": 1,
        "value_raw": str(value),
        "value": value,
        **extra,
    }


# Registers as the Agua IOT cloud reports them for a Nobis Fi.
REGISTER_MAP = {
    "comfortclima_ability_set": register(
        "comfortclima_ability_set", "SET", 33148, 0, 1, 0, enc_val=ON_OFF
    ),
    "comfortclima_restart_enable": register(
        "comfortclima_restart_enable", "ENABLE", 33148, 0, 255, 0
    ),
    "comfortclima_restart_set": register(
        "comfortclima_restart_set", "SET", 33152, 2, 5, 4, is_temperature=True
    ),
    "comfortclima_time_enable": register(
        "comfortclima_time_enable", "ENABLE", 33148, 0, 255, 0
    ),
    "comfortclima_time_set": register("comfortclima_time_set", "SET", 33150, 0, 9, 4),
}


def make_device(aguaiot_mock, comfort_clima):
    register_map = copy.deepcopy(REGISTER_MAP)
    for key in (
        "comfortclima_ability_set",
        "comfortclima_restart_enable",
        "comfortclima_time_enable",
    ):
        register_map[key]["value_raw"] = str(comfort_clima)
        register_map[key]["value"] = comfort_clima
    return build_device_from_fixture(aguaiot_mock, "nobis_fi", register_map)


async def setup(module, device):
    entities = []
    coordinator = MagicMock()
    coordinator.agua.devices = [device]
    config_entry = MagicMock()
    config_entry.runtime_data = coordinator
    config_entry.options = {}
    await module.async_setup_entry(
        None, config_entry, lambda new, update_before_add=False: entities.extend(new)
    )
    return {entity.entity_description.key: entity for entity in entities}


@pytest.mark.asyncio
@pytest.mark.parametrize("comfort_clima", [0, 1])
async def test_switch_is_always_created(aguaiot_mock, comfort_clima):
    entities = await setup(switch, make_device(aguaiot_mock, comfort_clima))
    entity = entities["comfortclima_ability_set"]
    assert entity.name == "Comfort Clima"
    assert entity.is_on is bool(comfort_clima)


@pytest.mark.asyncio
async def test_settings_are_created_while_comfort_clima_is_on(aguaiot_mock):
    entities = await setup(number, make_device(aguaiot_mock, 1))
    restart = entities["comfortclima_restart_set"]
    assert (
        restart.native_value,
        restart.native_min_value,
        restart.native_max_value,
    ) == (4, 2, 5)
    time = entities["comfortclima_time_set"]
    assert (time.native_value, time.native_min_value, time.native_max_value) == (
        4,
        0,
        9,
    )


@pytest.mark.asyncio
async def test_settings_follow_the_vendor_app_while_comfort_clima_is_off(aguaiot_mock):
    entities = await setup(number, make_device(aguaiot_mock, 0))
    assert "comfortclima_restart_set" not in entities
    assert "comfortclima_time_set" not in entities
