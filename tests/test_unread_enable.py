"""Entities whose enable register was not read when the platforms were set up."""

import copy
import json
import os
from unittest.mock import AsyncMock, MagicMock

import pytest

from tests.conftest import FIXTURES_DIR
from tests.helpers import build_device_from_fixture, load_component_module

pytest.importorskip(
    "homeassistant.components.switch", reason="homeassistant is required"
)

switch = load_component_module("switch")

KEY = "natural_mode_manual_set"


def multifire_register_map(unread_keys):
    """Leave out the offsets of unread_keys, as a buffer read missing them."""
    with open(os.path.join(FIXTURES_DIR, "piazzetta_multifire.json")) as f:
        register_map = copy.deepcopy(json.load(f))
    offsets = {register_map[key]["offset"] for key in unread_keys}
    for register in register_map.values():
        if register.get("offset") in offsets:
            register["value_raw"] = None
            register["value"] = None
    return register_map


async def setup_switches(aguaiot_mock, register_map):
    device = build_device_from_fixture(
        aguaiot_mock, "piazzetta_multifire", register_map
    )
    coordinator = MagicMock()
    coordinator.agua.devices = [device]
    config_entry = MagicMock()
    config_entry.runtime_data = coordinator

    created = []
    await switch.async_setup_entry(
        None, config_entry, lambda new, update=False: created.extend(new)
    )
    return {e.entity_description.key: e for e in created}


@pytest.mark.asyncio
async def test_unread_switch_is_created_unknown(aguaiot_mock):
    switches = await setup_switches(
        aguaiot_mock,
        multifire_register_map(["natural_mode_manual_enable", KEY]),
    )
    assert KEY in switches
    assert switches[KEY].is_on is None


@pytest.mark.asyncio
async def test_read_switch_keeps_boolean_state(aguaiot_mock):
    switches = await setup_switches(aguaiot_mock, multifire_register_map([]))
    assert switches[KEY].is_on is False


# Writable entities bound while their enable register was unread must not
# write once a later read shows the feature disabled.

number = load_component_module("number")
select = load_component_module("select")
switch_component = pytest.importorskip("homeassistant.components.switch")
select_component = pytest.importorskip("homeassistant.components.select")
const = load_component_module("const")
HomeAssistantError = pytest.importorskip("homeassistant.exceptions").HomeAssistantError


def register(key, offset, value, reg_type, enc_val=None):
    reg = {
        "reg_key": key,
        "reg_type": reg_type,
        "offset": offset,
        "mask": 255,
        "formula": "#",
        "formula_inverse": "#",
        "set_min": 0,
        "set_max": 5,
        "is_hex": False,
        "value_raw": None if value is None else str(value),
        "value": value,
    }
    if reg_type == "ENABLE":
        reg["enable_val"] = [{"value": 1}]
    if enc_val:
        reg["enc_val"] = enc_val
    return reg


def gated_device(aguaiot_mock, enable_value):
    """A device with feature_set gated by feature_enable."""
    enc_val = [
        {"lang": "ENG", "value": 0, "description": "Off"},
        {"lang": "ENG", "value": 1, "description": "On"},
    ]
    register_map = {
        "feature_enable": register("feature_enable", 1, enable_value, "ENABLE"),
        "feature_set": register("feature_set", 2, 1, "SET", enc_val),
    }
    device = build_device_from_fixture(aguaiot_mock, "gated", register_map)
    device.set_register_value = AsyncMock()
    device.set_register_value_description = AsyncMock()
    return device


def writable_entities(device, force_enabled=False):
    coordinator = MagicMock()
    coordinator.last_update_success = True
    return {
        "switch": switch.AguaIOTHeatingSwitch(
            coordinator,
            device,
            switch_component.SwitchEntityDescription(key="feature_set", name="Feature"),
        ),
        "number": number.AguaIOTHeatingNumber(
            coordinator,
            device,
            const.AguaIOTNumberEntityDescription(
                key="feature_set", name="Feature", force_enabled=force_enabled
            ),
        ),
        "select": select.AguaIOTHeatingSelect(
            coordinator,
            device,
            select_component.SelectEntityDescription(key="feature_set", name="Feature"),
        ),
    }


async def write(kind, entity):
    if kind == "switch":
        await entity.async_turn_on()
    elif kind == "number":
        await entity.async_set_native_value(1)
    else:
        await entity.async_select_option("On")


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["switch", "number", "select"])
async def test_disabled_after_read_is_unavailable_and_not_written(aguaiot_mock, kind):
    device = gated_device(aguaiot_mock, 0)
    entity = writable_entities(device)[kind]
    assert entity.available is False
    with pytest.raises(HomeAssistantError):
        await write(kind, entity)
    device.set_register_value.assert_not_called()
    device.set_register_value_description.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["switch", "number", "select"])
async def test_unread_enable_keeps_entity_available(aguaiot_mock, kind):
    device = gated_device(aguaiot_mock, None)
    entity = writable_entities(device)[kind]
    assert entity.available is True


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["switch", "number", "select"])
async def test_enabled_is_available(aguaiot_mock, kind):
    device = gated_device(aguaiot_mock, 1)
    assert writable_entities(device)[kind].available is True


def test_force_enabled_ignores_disabled_enable(aguaiot_mock):
    device = gated_device(aguaiot_mock, 0)
    entity = writable_entities(device, force_enabled=True)["number"]
    assert entity.available is True
