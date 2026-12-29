"""Construct a transport from validated config-entry data and options."""

from collections.abc import Mapping
from typing import Any

from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.helpers.httpx_client import get_async_client

from .aguaiot import aguaiot
from .const import (
    CONF_AIR_TEMP_FIX,
    CONF_API_URL,
    CONF_BLE_BOOTSTRAP_DEVICES,
    CONF_BLE_CHAR_UUID,
    CONF_BLE_SERVICE_UUID,
    CONF_BRAND,
    CONF_BRAND_ID,
    CONF_BUFFER_READ_TIMEOUT,
    CONF_CONNECTION_MODE,
    CONF_CUSTOMER_CODE,
    CONF_DEVICE_FIXES,
    CONF_HTTP_TIMEOUT,
    CONF_LANGUAGE,
    CONF_LOGIN_API_URL,
    CONF_MQTT_SETTINGS,
    CONF_UUID,
    CONNECTION_MODE_BLUETOOTH,
    CONNECTION_MODE_LOCAL_MQTT,
)
from .fixture import create_fixture_client
from .local_ble import DEFAULT_CHAR_UUID, DEFAULT_SERVICE_UUID, LocalBleAguaIOT
from .local_mqtt import LocalMqttAguaIOT


def build_client(
    hass: HomeAssistant,
    data: Mapping[str, Any],
    options: Mapping[str, Any],
    *,
    allow_fixtures: bool = True,
):
    """Use the same transport settings during validation and normal operation."""
    device_fixes = options.get(CONF_DEVICE_FIXES) or {}
    daily_limit = options.get("max_eeprom_writes_per_day")
    common = {
        "api_url": data[CONF_API_URL],
        "customer_code": data[CONF_CUSTOMER_CODE],
        "email": data[CONF_EMAIL],
        "password": data[CONF_PASSWORD],
        "unique_id": data[CONF_UUID],
        "login_api_url": data.get(CONF_LOGIN_API_URL),
        "brand_id": data.get(CONF_BRAND_ID),
        "brand": data.get(CONF_BRAND),
        "air_temp_fix": device_fixes.get(
            CONF_AIR_TEMP_FIX, options.get(CONF_AIR_TEMP_FIX, False)
        ),
        "language": options.get(CONF_LANGUAGE) or "ENG",
        "http_timeout": options.get(CONF_HTTP_TIMEOUT, 30),
        "buffer_read_timeout": options.get(CONF_BUFFER_READ_TIMEOUT, 30),
        "eeprom_limits": {}
        if daily_limit is None
        else {"max_eeprom_writes_per_day": daily_limit},
    }
    if allow_fixtures and (fixture := create_fixture_client(**common)) is not None:
        return fixture

    common["async_client"] = get_async_client(hass)
    mode = options.get(CONF_CONNECTION_MODE)
    cached_devices = data.get(CONF_BLE_BOOTSTRAP_DEVICES)
    if mode == CONNECTION_MODE_BLUETOOTH:
        return LocalBleAguaIOT(
            hass=hass,
            cached_devices=cached_devices,
            service_uuid=options.get(CONF_BLE_SERVICE_UUID, DEFAULT_SERVICE_UUID),
            char_uuid=options.get(CONF_BLE_CHAR_UUID, DEFAULT_CHAR_UUID),
            **common,
        )
    if mode == CONNECTION_MODE_LOCAL_MQTT:
        return LocalMqttAguaIOT(
            hass=hass,
            cached_devices=cached_devices,
            mqtt_settings=options.get(CONF_MQTT_SETTINGS) or {},
            **common,
        )
    return aguaiot(hass=hass, **common)
