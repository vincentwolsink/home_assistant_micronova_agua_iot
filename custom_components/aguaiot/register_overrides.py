"""Registers that local transports can read but cloud register maps lack.

The cloud register map of a stove only lists the registers the vendor app
uses. Some stoves expose more useful values in RAM, such as the state of the
pellet level sensor. The local transports (MQTT and Bluetooth) read the
offsets listed in the register map, so adding a register to the map is enough
to read it. Cloud reads use a server defined buffer and never return these
offsets, so the overrides are only applied by the local transports.

Overrides are keyed by the id of the cloud register map and are only added
when the map does not already define the register.
"""

from __future__ import annotations

import copy
from typing import Any

# Alarm reset (the "Reset Alarm" button) for Nobis maps, which have no reset
# register. On other Micronova maps (for example Jolly Mec) the reset is a write
# of 0 to the offset of the stove state, enabled only while the state is "alarm"
# or "alarm memory". The Nobis state is RAM offset 8, with 10 = ALARM and
# 11 = ALARM MEMORY (the values of alarms_enable). Tested on a Nobis Polygon and
# a Nobis A10 Light: the write clears the alarm and the stove goes back to off.
NOBIS_ALARM_RESET: dict[str, dict[str, Any]] = {
    "allarm_reset_get": {
        "reg_key": "allarm_reset_get",
        "reg_type": "GET",
        "offset": 8,
        "mask": 255,
        "formula": "#",
        "formula_inverse": "#",
        "is_hex": False,
        "is_word": False,
        "set_min": 0,
        "set_max": 11,
    },
    "allarm_reset_enable": {
        "reg_key": "allarm_reset_enable",
        "reg_type": "ENABLE",
        "offset": 8,
        "mask": 255,
        "formula": "#",
        "formula_inverse": "#",
        "is_hex": False,
        "is_word": False,
        "set_min": 0,
        "set_max": 11,
        "enable_val": [{"value": 10}, {"value": 11}],
    },
    "allarm_reset_set": {
        "reg_key": "allarm_reset_set",
        "reg_type": "SET",
        "offset": 8,
        "mask": 255,
        "formula": "#",
        "formula_inverse": "#",
        "is_hex": False,
        "is_word": False,
        "set_min": 0,
        "set_max": 11,
    },
}

REGISTER_OVERRIDES: dict[str, dict[str, dict[str, Any]]] = {
    # Bronpi "BRONPI PLUS RADIO" (tested on a Neva insert with a Navel 2.0
    # module). RAM offset 159 holds the capacitive pellet level sensor state:
    # around 220 while pellets cover the sensor, 8 once the level drops below
    # it. The remote then shows "DEPOSITO VAZIO" ("tank empty") while the
    # stove keeps burning the reserve.
    "B89772DB-3E76-4A4F-B03C-A1626EA1B49E": {
        "ris_pellet_ris_get": {
            "reg_key": "ris_pellet_ris_get",
            "reg_type": "GET",
            "offset": 159,
            "mask": 255,
            "formula": "IF(#<37,1,0)",
            "formula_inverse": "#",
            "is_hex": False,
            "is_word": False,
            "set_min": 0,
            "set_max": 255,
        },
    },
    # Nobis Polygon pellet boiler (Navel 2.0 module). EEPROM byte 33130 holds the
    # season chosen on the boiler display: 1 = summer (domestic hot water only),
    # 0 = winter (hot water and heating). Found by reading the EEPROM over
    # Bluetooth in summer, winter and summer again: it is the only byte that
    # follows the season (the three-way valve register follows it too, but only as
    # an effect). It is not in the Bluetooth buffers, so the local transport reads
    # it apart (see override_offsets). Writing goes through the EEPROM write budget
    # like every other offset >= 32768.
    "B2C86BA3-3747-4E71-A1F5-10D1D6390788": {
        "season_get": {
            "reg_key": "season_get",
            "reg_type": "GET",
            "offset": 33130,
            "mask": 255,
            "formula": "#",
            "formula_inverse": "#",
            "is_hex": False,
            "is_word": False,
            "set_min": 0,
            "set_max": 1,
            "enc_val": [
                {"value": 1, "lang": "ENG", "description": "Summer"},
                {"value": 0, "lang": "ENG", "description": "Winter"},
                {"value": 1, "lang": "ITA", "description": "Estate"},
                {"value": 0, "lang": "ITA", "description": "Inverno"},
                {"value": 1, "lang": "FRE", "description": "Été"},
                {"value": 0, "lang": "FRE", "description": "Hiver"},
                {"value": 1, "lang": "DEU", "description": "Sommer"},
                {"value": 0, "lang": "DEU", "description": "Winter"},
                {"value": 1, "lang": "SPA", "description": "Verano"},
                {"value": 0, "lang": "SPA", "description": "Invierno"},
                {"value": 1, "lang": "PRT", "description": "Verão"},
                {"value": 0, "lang": "PRT", "description": "Inverno"},
                {"value": 1, "lang": "NLD", "description": "Zomer"},
                {"value": 0, "lang": "NLD", "description": "Winter"},
            ],
        },
        "season_set": {
            "reg_key": "season_set",
            "reg_type": "SET",
            "offset": 33130,
            "mask": 255,
            "formula": "#",
            "formula_inverse": "#",
            "is_hex": False,
            "is_word": False,
            "set_min": 0,
            "set_max": 1,
            "enc_val": [
                {"value": 1, "lang": "ENG", "description": "Summer"},
                {"value": 0, "lang": "ENG", "description": "Winter"},
                {"value": 1, "lang": "ITA", "description": "Estate"},
                {"value": 0, "lang": "ITA", "description": "Inverno"},
                {"value": 1, "lang": "FRE", "description": "Été"},
                {"value": 0, "lang": "FRE", "description": "Hiver"},
                {"value": 1, "lang": "DEU", "description": "Sommer"},
                {"value": 0, "lang": "DEU", "description": "Winter"},
                {"value": 1, "lang": "SPA", "description": "Verano"},
                {"value": 0, "lang": "SPA", "description": "Invierno"},
                {"value": 1, "lang": "PRT", "description": "Verão"},
                {"value": 0, "lang": "PRT", "description": "Inverno"},
                {"value": 1, "lang": "NLD", "description": "Zomer"},
                {"value": 0, "lang": "NLD", "description": "Winter"},
            ],
        },
        **NOBIS_ALARM_RESET,
    },
    # Nobis A10 Light stove (Navel 2.0 module).
    "8E3645BA-7829-4CCB-9130-7032F17D15C7": {
        **NOBIS_ALARM_RESET,
    },
}


def override_offsets(id_registers_map: Any) -> list[int]:
    """Offsets of the overrides of a map, to read apart from the stove buffers.

    The Bluetooth buffers only hold the offsets of the vendor app, so the
    override offsets they do not contain are read with an explicit request.
    """
    overrides = REGISTER_OVERRIDES.get(str(id_registers_map).upper(), {})
    return sorted({int(register["offset"]) for register in overrides.values()})


def apply_register_overrides(
    id_registers_map: Any, register_map: dict[str, Any] | None
) -> dict[str, Any] | None:
    """Return the register map with the overrides for its map id added.

    Registers already present in the map are never replaced.
    """
    overrides = REGISTER_OVERRIDES.get(str(id_registers_map).upper())
    if not overrides or register_map is None:
        return register_map

    merged = dict(register_map)
    for key, register in overrides.items():
        if key not in merged:
            merged[key] = copy.deepcopy(register)
    return merged
