"""Direct MQTT credentials must not be included in exported diagnostics."""

from unittest.mock import MagicMock

import pytest

from tests.helpers import load_component_module


@pytest.mark.asyncio
async def test_direct_mqtt_settings_are_redacted():
    diagnostics = load_component_module("diagnostics")
    entry = MagicMock()
    entry.runtime_data.agua.devices = []
    entry.as_dict.return_value = {
        "data": {
            "ble_bootstrap_devices": [
                {
                    "device_info": {
                        "reg_code": "private-registration-code",
                        "security_code": "private-cloud-code",
                    }
                }
            ]
        },
        "options": {
            "mqtt_settings": {
                "hostname": "broker.example",
                "username": "private-user",
                "password": "private-test-secret",
            }
        },
    }
    result = await diagnostics.async_get_config_entry_diagnostics(MagicMock(), entry)
    assert "private-test-secret" not in str(result)
    assert "private-user" not in str(result)
    assert "private-registration-code" not in str(result)
    assert "private-cloud-code" not in str(result)


@pytest.mark.asyncio
async def test_device_diagnostics_keep_register_data_with_anonymous_identity():
    diagnostics = load_component_module("diagnostics")
    entry = MagicMock()
    entry.as_dict.return_value = {
        "unique_id": "test-account-only",
        "data": {
            "token": "test-access-only",
            "refresh_token": "test-refresh-only",
            "ble_bootstrap_devices": [
                {
                    "name": "test-device-only",
                    "device_info": {"credential": "test-nested-only"},
                }
            ],
        },
    }
    device = MagicMock()
    device.name = "test-device-only"
    device.registers = ["temp_air_get"]
    device.get_register.return_value = {"value": 21}
    entry.runtime_data.agua.devices = [device]

    result = await diagnostics.async_get_config_entry_diagnostics(MagicMock(), entry)

    assert result["devices"] == {"stove_1": {"temp_air_get": {"value": 21}}}
    for secret in (
        "test-account-only",
        "test-access-only",
        "test-refresh-only",
        "test-device-only",
        "test-nested-only",
    ):
        assert secret not in str(result)
