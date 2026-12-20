"""Test that failed writes are reported to Home Assistant."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from tests.helpers import AguaIOTError, build_device_from_fixture, load_component_module

pytest.importorskip(
    "homeassistant.components.number", reason="homeassistant is required"
)

from homeassistant.exceptions import HomeAssistantError

number = load_component_module("number")
const = load_component_module("const")


@pytest.mark.asyncio
async def test_async_set_native_value_failure_raises(aguaiot_mock, fixture_data):
    aguaiot_mock._request_writing = AsyncMock(
        side_effect=AguaIOTError("EEPROM write limit reached for this stove.")
    )
    device = build_device_from_fixture(
        aguaiot_mock, "nobis_a11", fixture_data["nobis_a11"]
    )
    coordinator_mock = MagicMock()
    coordinator_mock.async_request_refresh = AsyncMock()
    entity = number.AguaIOTHeatingNumber(
        coordinator_mock,
        device,
        # Like the Power number in NUMBERS: power_enable is 0 on this stove.
        const.AguaIOTNumberEntityDescription(
            key="power_set", name="Power", force_enabled=True
        ),
    )

    with pytest.raises(HomeAssistantError, match="EEPROM write limit reached"):
        await entity.async_set_native_value(3)

    coordinator_mock.async_request_refresh.assert_not_awaited()
