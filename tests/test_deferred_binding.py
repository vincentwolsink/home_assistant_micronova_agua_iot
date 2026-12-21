"""Entities whose enable register was not read at setup are added later.

Entities are created at setup from the registers that are enabled at that
time. When the read used at setup misses an enable register, the entity is
added once a later read shows the register enabled, and never created when
it shows the register disabled.
"""

import copy
import dataclasses
import json
import os
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from tests.conftest import FIXTURES_DIR
from tests.helpers import (
    build_device_from_fixture,
    compute_information_dict,
    load_component_module,
)

pytest.importorskip(
    "homeassistant.components.binary_sensor", reason="homeassistant is required"
)

binary_sensor = load_component_module("binary_sensor")
climate = load_component_module("climate")
registers = load_component_module("registers")

RESERVE_KEY = "pellet_reserve_get"
RESERVE_ENABLE = "pellet_reserve_enable"
CANALIZATION_ENABLES = ("canalization_1_enable", "canalization_2_enable")


def load_fixture(name):
    with open(os.path.join(FIXTURES_DIR, f"{name}.json")) as f:
        return copy.deepcopy(json.load(f))


def set_value(register_map, key, value):
    """Set a register value in the map, None leaves it unread."""
    register_map[key]["value_raw"] = None if value is None else str(value)
    register_map[key]["value"] = value


def read(device, register_map):
    """Apply a new buffer read to the device."""
    device.apply_raw_data(compute_information_dict(register_map))


class Platform:
    """Runs the setup of a platform and the coordinator updates after it."""

    def __init__(self, device):
        self.entities = []
        self.listeners = []
        self.unload = []
        self.coordinator = MagicMock()
        self.coordinator.agua.devices = [device]
        self.coordinator.async_add_listener.side_effect = self._add_listener
        self.config_entry = MagicMock()
        self.config_entry.runtime_data = self.coordinator
        self.config_entry.options = {}
        self.config_entry.async_on_unload.side_effect = self.unload.append

    def _add_listener(self, listener):
        self.listeners.append(listener)
        return lambda: self.listeners.remove(listener)

    def add_entities(self, new_entities, update_before_add=False):
        self.entities.extend(new_entities)

    def update(self):
        for listener in list(self.listeners):
            listener()

    def bound_keys(self):
        return [entity.entity_description.key for entity in self.entities]


async def setup_binary_sensors(device):
    platform = Platform(device)
    await binary_sensor.async_setup_entry(
        None, platform.config_entry, platform.add_entities
    )
    return platform


@pytest.fixture
def klover(aguaiot_mock):
    register_map = load_fixture("klover")
    set_value(register_map, RESERVE_ENABLE, None)
    device = build_device_from_fixture(aguaiot_mock, "klover", register_map)
    return device, register_map


@pytest.mark.asyncio
async def test_added_once_the_enable_register_reads_enabled(klover):
    device, register_map = klover
    platform = await setup_binary_sensors(device)
    assert RESERVE_KEY not in platform.bound_keys()
    assert len(platform.listeners) == 1

    # Still unread: nothing changes, the platform keeps waiting.
    platform.update()
    assert RESERVE_KEY not in platform.bound_keys()
    assert len(platform.listeners) == 1

    set_value(register_map, RESERVE_ENABLE, 2)
    read(device, register_map)
    platform.update()
    assert platform.bound_keys().count(RESERVE_KEY) == 1
    # Nothing is pending any more, so the listener is removed.
    assert platform.listeners == []


@pytest.mark.asyncio
async def test_not_created_when_the_enable_register_reads_disabled(klover):
    device, register_map = klover
    platform = await setup_binary_sensors(device)

    set_value(register_map, RESERVE_ENABLE, 0)
    read(device, register_map)
    platform.update()
    assert RESERVE_KEY not in platform.bound_keys()
    assert platform.listeners == []

    # A later read does not bring it back: binding is decided once read.
    set_value(register_map, RESERVE_ENABLE, 2)
    read(device, register_map)
    platform.update()
    assert RESERVE_KEY not in platform.bound_keys()


@pytest.mark.asyncio
async def test_no_listener_when_every_enable_register_was_read(aguaiot_mock):
    register_map = load_fixture("klover")
    set_value(register_map, RESERVE_ENABLE, 2)
    device = build_device_from_fixture(aguaiot_mock, "klover", register_map)
    platform = await setup_binary_sensors(device)
    assert RESERVE_KEY in platform.bound_keys()
    assert platform.listeners == []


@pytest.mark.asyncio
async def test_unload_removes_the_listener(klover):
    device, _ = klover
    platform = await setup_binary_sensors(device)
    assert len(platform.listeners) == 1
    for unload in platform.unload:
        unload()
    assert platform.listeners == []


@pytest.mark.asyncio
async def test_canalizations_added_once_enable_registers_read(
    aguaiot_mock, monkeypatch
):
    register_map = load_fixture("loto_multiair")
    expected = sorted(
        description.key
        for description in climate._canalization_descriptions(
            build_device_from_fixture(aguaiot_mock, "loto_multiair", register_map)
        )
    )
    assert expected

    unread_map = copy.deepcopy(register_map)
    for key in CANALIZATION_ENABLES:
        set_value(unread_map, key, None)
    device = build_device_from_fixture(aguaiot_mock, "loto_multiair", unread_map)

    platform = Platform(device)
    monkeypatch.setattr(
        climate,
        "entity_platform",
        SimpleNamespace(async_get_current_platform=lambda: MagicMock()),
    )
    await climate.async_setup_entry(None, platform.config_entry, platform.add_entities)
    canalizations = [
        e for e in platform.entities if isinstance(e, climate.AguaIOTCanalizationDevice)
    ]
    initial = {e.entity_description.key for e in canalizations}
    assert set(expected) - initial
    assert len(platform.listeners) == 1

    read(device, register_map)
    platform.update()
    keys = sorted(
        e.entity_description.key
        for e in platform.entities
        if isinstance(e, climate.AguaIOTCanalizationDevice)
    )
    assert keys == expected
    assert platform.listeners == []


@pytest.mark.asyncio
async def test_canalization_read_disabled_is_not_added_later(
    aguaiot_mock, fixture_data, monkeypatch
):
    """A canalization is decided once its enable register is read.

    It is not added when it later turns enabled while another canalization
    still waits for its enable register.
    """
    device = build_device_from_fixture(
        aguaiot_mock, "loto_multiair", fixture_data["loto_multiair"]
    )
    # canalization_1 is unread, canalization_2 reads disabled.
    state = {"canalization_1_enable": None, "canalization_2_enable": False}
    original_enabled = device.get_register_enabled
    original_unread = device.get_register_enable_unread
    monkeypatch.setattr(
        device,
        "get_register_enabled",
        lambda key: state[key] is True if key in state else original_enabled(key),
    )
    monkeypatch.setattr(
        device,
        "get_register_enable_unread",
        lambda key: state[key] is None if key in state else original_unread(key),
    )
    monkeypatch.setattr(
        climate,
        "entity_platform",
        SimpleNamespace(async_get_current_platform=lambda: MagicMock()),
    )

    def canalization_keys():
        return sorted(
            e.entity_description.key
            for e in platform.entities
            if isinstance(e, climate.AguaIOTCanalizationDevice)
        )

    platform = Platform(device)
    await climate.async_setup_entry(None, platform.config_entry, platform.add_entities)
    assert canalization_keys() == ["vent_main_set"]
    assert len(platform.listeners) == 1

    state["canalization_2_enable"] = True
    platform.update()
    assert canalization_keys() == ["vent_main_set"]
    assert len(platform.listeners) == 1

    state["canalization_1_enable"] = True
    platform.update()
    assert canalization_keys() == ["canalization_1_set", "vent_main_set"]
    assert platform.listeners == []


class FakeDevice:
    """A device with registers, their enable state and naming variants.

    enabled maps a register to True, False or None (enable register unread).
    """

    def __init__(self, enabled, aliases):
        self.enabled = enabled
        self.aliases = aliases

    def register_aliases(self, key):
        return self.aliases.get(key, [key] if key in self.enabled else [])

    def get_register_enabled(self, key):
        return self.enabled[key] is True

    def get_register_enable_unread(self, key):
        return self.enabled[key] is None


@dataclasses.dataclass(frozen=True)
class Description:
    key: str


def description(key):
    return Description(key)


def test_binder_prefers_an_enabled_variant_and_keeps_it():
    """An unread exact register does not replace an enabled variant later."""
    device = FakeDevice(
        enabled={"fan_set": None, "fan2_set": True},
        aliases={"fan_set": ["fan_set", "fan2_set"]},
    )
    binder = registers.DescriptionBinder(device, [description("fan_set")])
    assert [d.key for d in binder.bind()] == ["fan2_set"]
    assert not binder.pending

    device.enabled["fan_set"] = True
    assert binder.bind() == []


def test_binder_never_takes_a_claimed_register():
    """A pending description does not take the register of an entity."""
    device = FakeDevice(
        enabled={"temp_set": True, "temp2_set": None},
        aliases={
            "temp_set": ["temp_set", "temp2_set"],
            "temp2_set": ["temp2_set", "temp_set"],
        },
    )
    binder = registers.DescriptionBinder(
        device, [description("temp_set"), description("temp2_set")]
    )
    assert [d.key for d in binder.bind()] == ["temp_set"]
    assert binder.pending

    device.enabled["temp2_set"] = True
    assert [d.key for d in binder.bind()] == ["temp2_set"]
    assert not binder.pending


def test_binder_exact_register_wins_among_pending_descriptions():
    """Descriptions bound later still bind exact registers before variants."""
    device = FakeDevice(
        enabled={"vent_set": None, "vent2_set": None},
        aliases={
            "vent_set": ["vent_set", "vent2_set"],
            "vent2_set": ["vent2_set", "vent_set"],
        },
    )
    binder = registers.DescriptionBinder(
        device, [description("vent_set"), description("vent2_set")]
    )
    assert binder.bind() == []
    assert binder.pending

    device.enabled.update({"vent_set": True, "vent2_set": True})
    assert sorted(d.key for d in binder.bind()) == ["vent2_set", "vent_set"]
