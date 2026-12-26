"""Exercise account setup, migration and reauthentication against HA entries."""

from types import MappingProxyType, SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from homeassistant.config_entries import (
    SOURCE_REAUTH,
    SOURCE_USER,
    ConfigEntries,
    ConfigEntry,
)
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from tests.helpers import load_component_module

flow_module = load_component_module(
    "config_flow",
    stubbed_modules={
        "local_ble": {
            "DEFAULT_CHAR_UUID": "0000ffe1-0000-1000-8000-00805f9b34fb",
            "DEFAULT_SERVICE_UUID": "0000ffe5-0000-1000-8000-00805f9b34fb",
            "LocalBleAguaIOT": Mock,
        }
    },
)
component = load_component_module("__init__")
const = load_component_module("const")
account = load_component_module("account")
ACCOUNT_DATA = {
    **const.ENDPOINTS["MyPiazzetta"],
    "email": "test@example.invalid",
    "password": "old-test-password",
    "uuid": "original-app-id",
    "ble_bootstrap_devices": [{"id_device": "original-stove"}],
}


def make_entry(unique_id=None):
    return ConfigEntry(
        domain=const.DOMAIN,
        source=SOURCE_USER,
        title="MyPiazzetta",
        data=ACCOUNT_DATA,
        options={"connection_mode": const.CONNECTION_MODE_LOCAL_MQTT},
        version=1,
        minor_version=1,
        unique_id=unique_id,
        discovery_keys=MappingProxyType({}),
        subentries_data=None,
    )


async def prepare_entry(tmp_path, monkeypatch, entry):
    hass = HomeAssistant(str(tmp_path))
    hass.config_entries = ConfigEntries(hass, {})
    monkeypatch.setattr(hass.config_entries, "_async_schedule_save", Mock())
    monkeypatch.setattr(hass.config_entries, "async_setup", AsyncMock())
    await hass.config_entries.async_add(entry)
    return hass


def make_flow(hass, **context):
    flow = flow_module.AguaIOTConfigFlow()
    flow.hass = hass
    flow.context = context
    flow.handler = const.DOMAIN
    flow.flow_id = "test-flow"
    return flow


@pytest.mark.asyncio
async def test_reauth_updates_only_password_in_existing_entry(tmp_path, monkeypatch):
    entry = make_entry(unique_id="original-entry-unique-id")
    hass = await prepare_entry(tmp_path, monkeypatch, entry)
    reload = Mock()
    monkeypatch.setattr(hass.config_entries, "async_schedule_reload", reload)
    client = SimpleNamespace(connect=AsyncMock(), close=AsyncMock())
    build = Mock(return_value=client)
    monkeypatch.setattr(flow_module, "build_client", build)
    flow = make_flow(hass, source=SOURCE_REAUTH, entry_id=entry.entry_id)
    first = await flow.async_step_reauth(entry.data)
    assert first["step_id"] == "reauth_confirm"
    assert "old-test-password" not in repr(first["data_schema"])

    failure = flow_module.AguaIOTUnauthorized("Rejected credentials")
    client.connect.side_effect = [failure, None]
    answer = await flow.async_step_reauth_confirm({"password": "wrong-test-password"})
    assert answer["errors"] == {"base": "unauthorized"}
    assert entry.data == ACCOUNT_DATA
    reload.assert_not_called()

    answer = await flow.async_step_reauth_confirm({"password": "new-test-password"})
    assert answer["type"] is FlowResultType.ABORT
    assert answer["reason"] == "reauth_successful"
    assert hass.config_entries.async_get_entry(entry.entry_id) is entry
    assert entry.unique_id == "original-entry-unique-id"
    assert entry.options["connection_mode"] == const.CONNECTION_MODE_LOCAL_MQTT
    assert entry.data == ACCOUNT_DATA | {"password": "new-test-password"}
    reload.assert_called_once_with(entry.entry_id)
    assert client.close.await_count == 2
    assert build.call_args.kwargs == {"allow_fixtures": False}
    assert build.call_args.args[2]["connection_mode"] == const.CONNECTION_MODE_CLOUD


@pytest.mark.asyncio
async def test_existing_entry_migrates_and_spots_only_same_vendor_account(
    tmp_path, monkeypatch
):
    entry = make_entry()
    hass = await prepare_entry(tmp_path, monkeypatch, entry)
    identity = account.account_unique_id(ACCOUNT_DATA)
    assert await component.async_migrate_entry(hass, entry)
    assert entry.unique_id == identity
    assert entry.minor_version == 2
    assert entry.data == ACCOUNT_DATA

    client = SimpleNamespace(connect=AsyncMock(), close=AsyncMock())
    build = Mock(return_value=client)
    monkeypatch.setattr(flow_module, "build_client", build)
    original = {
        "endpoint": "MyPiazzetta",
        "email": " TEST@example.invalid ",
        "password": "test",
    }
    result = await make_flow(hass, source=SOURCE_USER).async_step_user(original)
    assert result["reason"] == "device_already_configured"
    build.assert_not_called()

    flow = make_flow(hass, source=SOURCE_USER)
    result = await flow.async_step_user(original | {"endpoint": "MySuperior"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert flow.context["unique_id"] != identity
    assert result["data"]["brand"] == "superior"
    client.close.assert_awaited_once()
