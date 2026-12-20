"""Pellet reserve binary sensor (pellet_reserve_get).

Klover stoves report the capacitive pellet reserve sensor in a bit of RAM
offset 12 (mask 64). The sensor is only created when the stove has the
reserve function enabled through pellet_reserve_enable.
"""

import copy
import json
import os
from unittest.mock import MagicMock

import pytest

from tests.conftest import FIXTURES_DIR
from tests.helpers import build_device_from_fixture, load_component_module

pytest.importorskip(
    "homeassistant.components.binary_sensor", reason="homeassistant is required"
)

binary_sensor = load_component_module("binary_sensor")

KEY = "pellet_reserve_get"


def klover_register_map(enable, reserve_raw):
    with open(os.path.join(FIXTURES_DIR, "klover.json")) as f:
        register_map = copy.deepcopy(json.load(f))
    register_map["pellet_reserve_enable"]["value_raw"] = str(enable)
    register_map["pellet_reserve_enable"]["value"] = enable
    register_map[KEY]["value_raw"] = str(reserve_raw)
    register_map[KEY]["value"] = reserve_raw // 64
    return register_map


async def reserve_entity(aguaiot_mock, register_map):
    device = build_device_from_fixture(aguaiot_mock, "klover", register_map)
    coordinator = MagicMock()
    coordinator.agua.devices = [device]
    config_entry = MagicMock()
    config_entry.runtime_data = coordinator

    created = []
    await binary_sensor.async_setup_entry(
        None, config_entry, lambda new, update=False: created.extend(new)
    )
    matches = [e for e in created if e.entity_description.key == KEY]
    return matches[0] if matches else None


@pytest.mark.asyncio
@pytest.mark.parametrize("enable", [1, 2])
async def test_pellet_reserve_loaded(aguaiot_mock, enable):
    entity = await reserve_entity(aguaiot_mock, klover_register_map(enable, 0))
    assert entity is not None
    assert entity.name == "Pellet Level Low"
    assert entity.is_on is False


@pytest.mark.asyncio
async def test_pellet_reserve_low(aguaiot_mock):
    entity = await reserve_entity(aguaiot_mock, klover_register_map(2, 64))
    assert entity is not None
    assert entity.is_on is True
    assert entity.icon == "mdi:fire-alert"


@pytest.mark.asyncio
async def test_pellet_reserve_disabled(aguaiot_mock):
    entity = await reserve_entity(aguaiot_mock, klover_register_map(0, 0))
    assert entity is None


@pytest.mark.asyncio
async def test_pellet_reserve_enable_unread_at_setup(aguaiot_mock):
    """An enable register missing from the first read must not drop the entity.

    Entities are bound once at setup. When the buffer read that setup uses
    does not return the enable register (the Wi-Fi module answered with a
    reading error or left the offset out), the entity is created and stays
    unknown until the register is read, instead of being skipped until the
    next restart.
    """
    register_map = klover_register_map(2, 0)
    register_map["pellet_reserve_enable"]["value_raw"] = None
    register_map["pellet_reserve_enable"]["value"] = None
    register_map[KEY]["value_raw"] = None
    register_map[KEY]["value"] = None
    entity = await reserve_entity(aguaiot_mock, register_map)
    assert entity is not None
    assert entity.is_on is None
