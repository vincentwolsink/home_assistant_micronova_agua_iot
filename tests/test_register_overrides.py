"""Test the register overrides applied by the local transports."""

import pytest

from tests.helpers import load_component_module

overrides_module = load_component_module("register_overrides")
apply_register_overrides = overrides_module.apply_register_overrides

BRONPI_MAP_ID = "B89772DB-3E76-4A4F-B03C-A1626EA1B49E"


class TestApplyRegisterOverrides:
    def test_adds_pellet_sensor_for_bronpi_map(self):
        register_map = {"status_get": {"offset": 33}}

        result = apply_register_overrides(BRONPI_MAP_ID, register_map)

        assert result["status_get"] == {"offset": 33}
        assert result["ris_pellet_ris_get"]["offset"] == 159
        assert result["ris_pellet_ris_get"]["formula"] == "IF(#<37,1,0)"

    def test_map_id_match_is_case_insensitive(self):
        result = apply_register_overrides(BRONPI_MAP_ID.lower(), {})

        assert "ris_pellet_ris_get" in result

    def test_does_not_modify_input_map(self):
        register_map = {"status_get": {"offset": 33}}

        apply_register_overrides(BRONPI_MAP_ID, register_map)

        assert register_map == {"status_get": {"offset": 33}}

    def test_keeps_register_already_in_map(self):
        existing = {"offset": 42, "formula": "#"}
        register_map = {"ris_pellet_ris_get": existing}

        result = apply_register_overrides(BRONPI_MAP_ID, register_map)

        assert result["ris_pellet_ris_get"] is existing

    def test_other_map_is_unchanged(self):
        register_map = {"status_get": {"offset": 33}}

        assert apply_register_overrides(5, register_map) is register_map

    def test_missing_map_is_unchanged(self):
        assert apply_register_overrides(BRONPI_MAP_ID, None) is None

    def test_returned_registers_are_copies(self):
        first = apply_register_overrides(BRONPI_MAP_ID, {})
        first["ris_pellet_ris_get"]["offset"] = 1

        second = apply_register_overrides(BRONPI_MAP_ID, {})

        assert second["ris_pellet_ris_get"]["offset"] == 159


NOBIS_MAP_ID = "B2C86BA3-3747-4E71-A1F5-10D1D6390788"


class TestNobisSeasonRegister:
    def test_adds_season_registers_for_nobis_map(self):
        result = apply_register_overrides(NOBIS_MAP_ID, {"status_get": {"offset": 8}})

        for key, reg_type in (("season_get", "GET"), ("season_set", "SET")):
            season = result[key]
            assert season["reg_type"] == reg_type
            assert season["offset"] == 33130
            assert season["mask"] == 255
            assert (season["set_min"], season["set_max"]) == (0, 1)
        descriptions = {
            (e["lang"], e["value"]): e["description"]
            for e in result["season_get"]["enc_val"]
        }
        assert descriptions[("ENG", 1)] == "Summer"
        assert descriptions[("ENG", 0)] == "Winter"
        assert descriptions[("ITA", 1)] == "Estate"
        assert descriptions[("ITA", 0)] == "Inverno"

    def test_override_offsets_lists_the_extra_offsets(self):
        assert overrides_module.override_offsets(NOBIS_MAP_ID.lower()) == [8, 33130]
        assert overrides_module.override_offsets(BRONPI_MAP_ID) == [159]
        assert overrides_module.override_offsets("unknown") == []

    def test_season_value_description(self, devices_from_fixtures):
        device = devices_from_fixtures["go_heat"]
        device._Device__register_map_dict = apply_register_overrides(NOBIS_MAP_ID, {})
        device.apply_raw_data({33130: 1})
        assert device.get_register_value_description("season_get", "ENG") == "Summer"
        device.apply_raw_data({33130: 0})
        assert device.get_register_value_description("season_get", "ITA") == "Inverno"
        # a language without its own descriptions falls back to English
        assert device.get_register_value_description("season_get", "DAN") == "Winter"


NOBIS_A10_LIGHT_MAP_ID = "8E3645BA-7829-4CCB-9130-7032F17D15C7"


@pytest.mark.parametrize("map_id", [NOBIS_MAP_ID, NOBIS_A10_LIGHT_MAP_ID])
class TestNobisAlarmResetRegister:
    def test_reset_writes_the_state_offset(self, map_id):
        result = apply_register_overrides(map_id, {})

        assert result["allarm_reset_set"]["reg_type"] == "SET"
        assert result["allarm_reset_set"]["offset"] == 8
        assert result["allarm_reset_enable"]["reg_type"] == "ENABLE"
        assert [e["value"] for e in result["allarm_reset_enable"]["enable_val"]] == [
            10,
            11,
        ]

    def test_reset_is_enabled_only_in_alarm_states(self, map_id, devices_from_fixtures):
        device = devices_from_fixtures["go_heat"]
        device._Device__register_map_dict = apply_register_overrides(map_id, {})
        for state, enabled in (
            (11, True),
            (10, True),
            (0, False),
            (5, False),
            (7, False),
        ):
            device.apply_raw_data({8: state})
            assert device.get_register_enabled("allarm_reset_set") is enabled
            assert device.get_register_value("allarm_reset_set") == state


class TestNobisA10LightOverrides:
    def test_only_adds_the_alarm_reset(self):
        result = apply_register_overrides(NOBIS_A10_LIGHT_MAP_ID, {})

        assert set(result) == {
            "allarm_reset_get",
            "allarm_reset_enable",
            "allarm_reset_set",
        }

    def test_override_offsets_lists_the_state_offset(self):
        assert overrides_module.override_offsets(NOBIS_A10_LIGHT_MAP_ID) == [8]
