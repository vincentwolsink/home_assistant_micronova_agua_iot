"""Test the pellet load against a simulated stove."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from tests.helpers import (
    AguaIOTError,
    build_device_from_fixture,
    load_component_module,
    make_pellet_register_map,
)

pytest.importorskip("homeassistant.exceptions", reason="homeassistant is required")

pellet_load = load_component_module("pellet_load")

KEYS = {"load_pellet_set": 40, "stpr_set": 24, "toutp_set": 46}


class Stove:
    """Registers of a stove. The values of a load end with its countdown."""

    def __init__(self, status=0, clears=True):
        self.values = {"status": status, **dict.fromkeys(KEYS, 0)}
        self.clears = clears
        self.writes = []
        self.end = None
        self.error = None

    def write(self, items):
        self.writes.append(dict(items))
        self.values.update(items)
        loop = asyncio.get_running_loop()
        if "load_pellet_set" in items:
            if self.end:
                self.end.cancel()
            if items["load_pellet_set"]:
                self.end = loop.call_later(items["load_pellet_set"], self.finish)

    def finish(self):
        self.values.update({"load_pellet_set": 0, "toutp_set": 0})
        if self.clears:
            self.values["stpr_set"] = 0


@pytest.fixture
def fast(monkeypatch):
    """Run a load of 1 second in 10 ms."""
    sleep = asyncio.sleep
    monkeypatch.setattr(
        pellet_load.asyncio, "sleep", lambda delay: sleep(delay / 100), raising=True
    )
    return sleep


def make(aguaiot_mock, stove):
    device = build_device_from_fixture(
        aguaiot_mock, "test", make_pellet_register_map(0)
    )
    reads = {}

    async def update():
        if stove.error:
            raise stove.error
        reads.clear()
        reads.update(stove.values)

    async def request_writing(_device, items):
        if stove.error:
            raise stove.error
        stove.write(items)

    device.update = AsyncMock(side_effect=update)
    aguaiot_mock._request_writing = AsyncMock(side_effect=request_writing)
    device.get_register_value = lambda key: reads.get(key, 0)
    device.get_register_enabled = lambda key: reads.get("status") == 0
    device.get_register_enable_unread = lambda key: reads.get("status") is None

    coordinator = MagicMock()
    coordinator.config_entry.async_create_background_task = lambda hass, coro, name: (
        asyncio.get_running_loop().create_task(coro)
    )
    return pellet_load.PelletLoad(coordinator, device, "load_pellet_set")


@pytest.mark.asyncio
@pytest.mark.parametrize(("duration", "written"), [(30, 30), (200, 200), (250, 200)])
async def test_start(aguaiot_mock, fast, duration, written):
    stove = Stove()
    load = make(aguaiot_mock, stove)

    await load.async_start(duration)

    assert stove.writes == [
        {"toutp_set": written, "load_pellet_set": written},
        {"stpr_set": 237},
    ]
    load._cancel_check()
    stove.end.cancel()


@pytest.mark.asyncio
async def test_start_refused_when_stove_is_on(aguaiot_mock, fast):
    stove = Stove(status=1)
    load = make(aguaiot_mock, stove)

    with pytest.raises(pellet_load.HomeAssistantError, match="while it is off"):
        await load.async_start(30)

    assert stove.writes == []
    assert load._check_task is None


@pytest.mark.asyncio
async def test_check_writes_nothing_when_the_stove_stopped(aguaiot_mock, fast):
    stove = Stove()
    load = make(aguaiot_mock, stove)
    await load.async_start(4)
    stove.end.cancel()
    stove.finish()
    stove.writes.clear()

    await load._check_task

    assert stove.writes == []


@pytest.mark.asyncio
async def test_check_stops_the_auger(aguaiot_mock, fast):
    stove = Stove(clears=False)
    load = make(aguaiot_mock, stove)
    await load.async_start(4)
    stove.end.cancel()

    await load._check_task

    assert stove.writes[2:] == [{"stpr_set": 0}]


@pytest.mark.asyncio
@pytest.mark.parametrize("unknown", ["stpr_set", "status"])
async def test_check_retries_unknown_values(aguaiot_mock, fast, unknown):
    """A failed read of the wifi module is no proof that the auger stopped."""
    stove = Stove(clears=False)
    load = make(aguaiot_mock, stove)
    await load.async_start(4)
    stove.end.cancel()
    known = stove.values[unknown]
    stove.values[unknown] = None
    load._device.update.reset_mock()

    while load._device.update.await_count < 2:
        await fast(0.001)
    assert len(stove.writes) == 2
    stove.values[unknown] = known
    await load._check_task

    assert stove.writes[2:] == [{"stpr_set": 0}]


@pytest.mark.asyncio
async def test_check_leaves_a_started_stove_alone(aguaiot_mock, fast):
    stove = Stove(clears=False)
    load = make(aguaiot_mock, stove)
    await load.async_start(4)
    stove.end.cancel()
    stove.values["status"] = 1

    await load._check_task

    assert len(stove.writes) == 2


@pytest.mark.asyncio
async def test_stop(aguaiot_mock, fast):
    stove = Stove()
    load = make(aguaiot_mock, stove)
    await load.async_start(30)
    check = load._check_task

    await load.async_stop()
    await fast(0)

    assert stove.writes[-1] == {"stpr_set": 0, "toutp_set": 0, "load_pellet_set": 0}
    assert check.cancelled()


@pytest.mark.asyncio
async def test_stop_refused_when_stove_is_on(aguaiot_mock, fast):
    stove = Stove(status=1)
    load = make(aguaiot_mock, stove)

    with pytest.raises(pellet_load.HomeAssistantError, match="is not off"):
        await load.async_stop()

    assert stove.writes == []


@pytest.mark.asyncio
async def test_failed_stop_keeps_the_check(aguaiot_mock, fast):
    stove = Stove()
    load = make(aguaiot_mock, stove)
    await load.async_start(30)
    stove.error = AguaIOTError("offline")

    with pytest.raises(pellet_load.HomeAssistantError, match="offline"):
        await load.async_stop()

    assert not load._check_task.done()
    load._cancel_check()
    stove.end.cancel()


@pytest.mark.asyncio
async def test_stop_waits_for_a_starting_load(aguaiot_mock, fast):
    """The write of stpr_set must not follow the stop."""
    stove = Stove()
    load = make(aguaiot_mock, stove)
    start = asyncio.create_task(load.async_start(30))
    while not stove.writes:
        await fast(0)

    await load.async_stop()
    await start

    assert stove.values["stpr_set"] == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("stop_first", [True, False])
async def test_check_of_an_earlier_load_spares_a_later_one(
    aguaiot_mock, fast, stop_first
):
    stove = Stove()
    load = make(aguaiot_mock, stove)
    await load.async_start(10)
    if stop_first:
        await load.async_stop()
    await load.async_start(200)

    # Well past the check of the first load
    await fast(0.3)

    assert stove.values["stpr_set"] == 237
    load._cancel_check()
    stove.end.cancel()


@pytest.mark.asyncio
async def test_close(aguaiot_mock, fast):
    stove = Stove()
    load = make(aguaiot_mock, stove)

    await load.async_close()
    assert stove.writes == []

    await load.async_start(30)
    await load.async_close()
    assert stove.values["stpr_set"] == stove.values["load_pellet_set"] == 0


@pytest.mark.asyncio
async def test_close_survives_an_offline_stove(aguaiot_mock, fast):
    stove = Stove()
    load = make(aguaiot_mock, stove)
    await load.async_start(30)
    stove.error = AguaIOTError("offline")

    await load.async_close()

    load._cancel_check()
    stove.end.cancel()
