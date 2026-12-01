"""The raw read of the device (every offset, mapped or not) is kept and exported in the diagnostics."""

from unittest.mock import MagicMock

import pytest

from tests.helpers import build_device_from_fixture, load_component_module

REGISTER_MAP = {
    "temp_get": {
        "reg_key": "temp_get",
        "reg_type": "GET",
        "offset": 10,
        "mask": 255,
        "formula": "#",
        "set_min": 0,
        "set_max": 100,
    }
}


def test_device_keeps_a_copy_of_the_raw_read(aguaiot_mock):
    device = build_device_from_fixture(aguaiot_mock, "test", REGISTER_MAP)
    raw = {10: 55, 129: 1, 33134: 0}
    device.apply_raw_data(raw)
    assert device.raw_data == raw
    raw[10] = 0
    assert device.raw_data[10] == 55  # copy of the input
    device.raw_data[10] = 1
    assert device.raw_data[10] == 55  # and the property returns a copy too


@pytest.mark.asyncio
async def test_diagnostics_export_raw_offsets_with_string_keys(aguaiot_mock):
    diagnostics = load_component_module("diagnostics")
    device = build_device_from_fixture(aguaiot_mock, "test", REGISTER_MAP)
    device.apply_raw_data({33134: 0, 10: 55, 129: 1})
    entry = MagicMock()
    entry.runtime_data.agua.devices = [device]
    entry.as_dict.return_value = {"data": {}, "options": {}}
    result = await diagnostics.async_get_config_entry_diagnostics(MagicMock(), entry)
    raw = result["raw_offsets"][device.name]
    assert raw == {"10": 55, "129": 1, "33134": 0}
    assert list(raw) == ["10", "129", "33134"]  # in offset order


def load_diff_tool():
    import importlib.util
    import os

    path = os.path.join(os.path.dirname(__file__), "..", "tools", "diff_raw_offsets.py")
    spec = importlib.util.spec_from_file_location("diff_raw_offsets", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_download(tmp_path, name, raw_offsets, devices=None):
    import json

    path = tmp_path / name
    path.write_text(
        json.dumps({"data": {"devices": devices or {}, "raw_offsets": raw_offsets}})
    )
    return str(path)


def test_diff_tool_finds_the_setting_and_survives_missing_offsets(tmp_path, capsys):
    tool = load_diff_tool()
    devices = {"Stove": {"temp_get": {"offset": 10}}}
    a = write_download(
        tmp_path, "a.json", {"Stove": {"10": 20, "33130": 1, "5": 7}}, devices
    )
    b = write_download(tmp_path, "b.json", {"Stove": {"10": 21, "33130": 0}})
    c = write_download(tmp_path, "c.json", {"Stove": {"10": 22, "33130": 1, "5": 7}})
    tool.main([a, b, c])
    out = capsys.readouterr().out
    candidates = out.split("CANDIDATES")[1].split("CHANGING ANYWAY")[0]
    assert "offset  33130" in candidates
    assert "offset      5" not in candidates
    assert "NOT IN EVERY DOWNLOAD (1)" in out and "B=-" in out


def test_diff_tool_needs_a_device_choice_with_more_devices(tmp_path, capsys):
    tool = load_diff_tool()
    raw = {"Stove": {"1": 1}, "Boiler": {"1": 2}}
    files = [write_download(tmp_path, f"{n}.json", raw) for n in "abc"]
    with pytest.raises(SystemExit) as err:
        tool.main(files)
    assert "--device" in str(err.value)
    tool.main(["--device", "Boiler", *files])
    assert "device: Boiler" in capsys.readouterr().out
