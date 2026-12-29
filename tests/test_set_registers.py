"""Test batched register writes via the set_registers climate entity service."""

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from tests.helpers import (
    AguaIOTError,
    build_device_from_fixture,
    build_device_without_values,
    load_component_module,
)

pytest.importorskip(
    "homeassistant.components.climate", reason="homeassistant is required"
)

from homeassistant.exceptions import HomeAssistantError

climate = load_component_module("climate")

BASE = Path(__file__).parents[1] / "custom_components/aguaiot"

REGISTER_MAP = {
    "power_set": {
        "reg_key": "power_set",
        "offset": 33120,
        "mask": 65535,
        "formula": "#",
        "formula_inverse": "#",
        "set_min": 1,
        "set_max": 7,
        "is_hex": False,
        "reg_type": "SET",
        "value_raw": "5",
        "value": 5,
    },
    "vent_front_set": {
        "reg_key": "vent_front_set",
        "offset": 33132,
        "mask": 65535,
        "formula": "#",
        "formula_inverse": "#",
        "set_min": 0,
        "set_max": 8,
        "is_hex": False,
        "reg_type": "SET",
        "value_raw": "4",
        "value": 4,
        "enc_val": [
            {"value": 0, "lang": "ENG", "description": "OFF"},
            {"value": 4, "lang": "ENG", "description": "4"},
            {"value": 8, "lang": "ENG", "description": "AUTO"},
        ],
    },
    "canalization_sx_set": {
        "reg_key": "canalization_sx_set",
        "offset": 33136,
        "mask": 65535,
        "formula": "#",
        "formula_inverse": "#",
        "set_min": 0,
        "set_max": 8,
        "is_hex": False,
        "reg_type": "SET",
        "value_raw": "0",
        "value": 0,
        "enc_val": [
            {"value": 0, "lang": "ENG", "description": "OFF"},
            {"value": 6, "lang": "ENG", "description": "6"},
        ],
    },
    "status_managed_get": {
        "reg_key": "status_managed_get",
        "offset": 232,
        "mask": 255,
        "formula": "#",
        "formula_inverse": "#",
        "set_min": 0,
        "set_max": 255,
        "is_hex": False,
        "reg_type": "GET",
        "value_raw": "85",
        "value": 85,
        "enc_val": [
            {"value": 85, "lang": "ENG", "description": "ON"},
            {"value": 170, "lang": "ENG", "description": "OFF"},
        ],
    },
}


def make_coordinator():
    coordinator = MagicMock()
    coordinator.last_update_success = True
    coordinator.async_request_refresh = AsyncMock()
    return coordinator


@pytest.fixture
def stove_entity(aguaiot_mock):
    aguaiot_mock._request_writing = AsyncMock()
    device = build_device_from_fixture(aguaiot_mock, "nobis", REGISTER_MAP)
    coordinator = make_coordinator()
    return climate.AguaIOTAirDevice(coordinator, device), coordinator, device


@pytest.mark.asyncio
async def test_set_registers_batches_changed_values_and_skips_unchanged(
    aguaiot_mock, stove_entity
):
    entity, coordinator, device = stove_entity

    await entity.set_registers(
        {
            "power_set": 2,
            "vent_front_set": "off",
            "canalization_sx_set": "OFF",  # already raw=0, must be skipped
        }
    )

    aguaiot_mock._request_writing.assert_awaited_once_with(
        device,
        {"power_set": 2, "vent_front_set": 0},
    )
    coordinator.async_request_refresh.assert_awaited_once()


@pytest.mark.asyncio
async def test_set_registers_skips_entire_write_when_all_unchanged(
    aguaiot_mock, stove_entity
):
    entity, coordinator, _device = stove_entity

    await entity.set_registers(
        {
            "power_set": 5,
            "vent_front_set": "4",
            "canalization_sx_set": "OFF",
        }
    )

    aguaiot_mock._request_writing.assert_not_awaited()
    coordinator.async_request_refresh.assert_not_awaited()


@pytest.mark.asyncio
async def test_set_registers_force_writes_when_skip_unchanged_false(
    aguaiot_mock, stove_entity
):
    entity, coordinator, device = stove_entity

    await entity.set_registers(
        {"power_set": 5, "canalization_sx_set": "OFF"},
        skip_unchanged=False,
    )

    aguaiot_mock._request_writing.assert_awaited_once_with(
        device,
        {"power_set": 5, "canalization_sx_set": 0},
    )
    coordinator.async_request_refresh.assert_awaited_once()


@pytest.mark.asyncio
async def test_set_registers_never_skips_command_or_unread_registers(aguaiot_mock):
    aguaiot_mock._request_writing = AsyncMock()
    device = build_device_from_fixture(aguaiot_mock, "nobis", REGISTER_MAP)
    coordinator = make_coordinator()
    entity = climate.AguaIOTAirDevice(coordinator, device)

    await entity.set_registers({"status_managed_get": "ON"})
    aguaiot_mock._request_writing.assert_awaited_once_with(
        device, {"status_managed_get": 85}
    )

    aguaiot_mock._request_writing.reset_mock()
    unread_device = build_device_without_values(aguaiot_mock, "unread", REGISTER_MAP)
    unread_entity = climate.AguaIOTAirDevice(make_coordinator(), unread_device)
    await unread_entity.set_registers({"power_set": 5})
    aguaiot_mock._request_writing.assert_awaited_once_with(
        unread_device, {"power_set": 5}
    )


@pytest.mark.asyncio
async def test_set_registers_accepts_described_values_outside_limits(
    aguaiot_mock, fixture_data
):
    aguaiot_mock._request_writing = AsyncMock()
    device = build_device_from_fixture(
        aguaiot_mock, "loto_multiair", fixture_data["loto_multiair"]
    )
    coordinator = make_coordinator()
    entity = climate.AguaIOTAirDevice(coordinator, device)

    await entity.set_registers({"vent_main_set": "Off"}, skip_unchanged=False)

    aguaiot_mock._request_writing.assert_awaited_once_with(device, {"vent_main_set": 0})
    coordinator.async_request_refresh.assert_awaited_once()


@pytest.mark.asyncio
async def test_set_registers_errors_raise_home_assistant_error(
    aguaiot_mock, stove_entity
):
    entity, coordinator, _device = stove_entity

    with pytest.raises(HomeAssistantError, match="Unknown register"):
        await entity.set_registers({"nonexistent_register": 1})

    with pytest.raises(HomeAssistantError, match="Value must be between"):
        await entity.set_registers({"power_set": 99})

    aguaiot_mock._request_writing.side_effect = AguaIOTError(
        "EEPROM write limit reached"
    )
    with pytest.raises(HomeAssistantError, match="EEPROM write limit reached"):
        await entity.set_registers({"power_set": 2})

    coordinator.async_request_refresh.assert_not_awaited()


@pytest.mark.asyncio
async def test_set_registers_empty_mapping_is_noop(aguaiot_mock, stove_entity):
    entity, coordinator, _device = stove_entity
    await entity.set_registers({})
    aguaiot_mock._request_writing.assert_not_awaited()
    coordinator.async_request_refresh.assert_not_awaited()


@pytest.mark.asyncio
async def test_climate_setup_registers_set_registers_service(
    aguaiot_mock, fixture_data, monkeypatch
):
    device = build_device_from_fixture(
        aguaiot_mock, "nobis_a11", fixture_data["nobis_a11"]
    )
    coordinator = MagicMock()
    coordinator.agua.devices = [device]
    config_entry = MagicMock(options={}, runtime_data=coordinator)
    platform_mock = MagicMock()
    monkeypatch.setattr(
        climate.entity_platform, "async_get_current_platform", lambda: platform_mock
    )

    await climate.async_setup_entry(MagicMock(), config_entry, MagicMock())

    registered = [
        call.args[0]
        for call in platform_mock.async_register_entity_service.call_args_list
    ]
    assert "sync_clock" in registered
    assert "set_registers" in registered


@pytest.mark.asyncio
async def test_set_registers_counts_as_one_eeprom_attempt(eeprom_hass):
    from tests.helpers import aguaiot

    client = aguaiot(
        "https://example.com",
        "123456",
        "a@b.c",
        "pw",
        "uuid",
        async_client=MagicMock(),
        hass=eeprom_hass,
    )
    client.handle_webcall = AsyncMock(
        side_effect=[
            {"idRequest": "job-1"},
            {"jobAnswerStatus": "completed", "jobAnswerData": {"Cmd": "ok"}},
        ]
    )
    device = build_device_from_fixture(client, "DEV_BATCH", REGISTER_MAP)
    coordinator = make_coordinator()
    entity = climate.AguaIOTAirDevice(coordinator, device)

    # All unchanged -> 0 EEPROM reservations, no web calls
    await entity.set_registers({"power_set": 5, "vent_front_set": "4"})
    assert eeprom_hass.data == {}
    client.handle_webcall.assert_not_awaited()

    # Multiple changed EEPROM registers -> exactly 1 EEPROM reservation
    await entity.set_registers(
        {
            "power_set": 2,
            "vent_front_set": "OFF",
            "canalization_sx_set": "6",
        }
    )
    budget = eeprom_hass.data["aguaiot"]["eeprom_budgets"]["DEV_BATCH"]
    assert len(budget.history) == 1
    assert client.handle_webcall.await_args_list[0].args[0] == "POST"
    sent_payload = client.handle_webcall.await_args_list[0].args[2]
    assert sent_payload["Items"] == [33120, 33132, 33136]
    assert sent_payload["Values"] == [2, 0, 6]


@pytest.mark.parametrize("language", ["en", "de", "fr", "it", "nl", "pt"])
def test_set_registers_translations_complete(language):
    data = json.loads((BASE / f"translations/{language}.json").read_text())
    service = data["services"]["set_registers"]
    assert service["name"].strip()
    assert service["description"].strip()
    for field in ("registers", "skip_unchanged"):
        assert service["fields"][field]["name"].strip()
        assert service["fields"][field]["description"].strip()
