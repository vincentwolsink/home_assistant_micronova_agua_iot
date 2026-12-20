"""Entities whose enable register was not read when the platforms were set up."""

import copy
import json
import os
from unittest.mock import MagicMock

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
