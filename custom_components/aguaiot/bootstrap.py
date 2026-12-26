"""Decode local transport devices from bootstrap data."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .aguaiot import Device
from .eeprom import clean_mac
from .register_overrides import apply_register_overrides


def restore_cached_device(
    transport, entry: dict[str, Any], *, allow_legacy_mqtt: bool = False
) -> Device:
    """Restore a device while keeping mutable values independent of the entry."""
    register_map = entry.get("register_map")
    if allow_legacy_mqtt:
        register_map = register_map or entry.get("registers")
        is_online = entry.get("is_online", True)
        name_product = entry.get("name_product", "Pellet Stove")
    else:
        is_online = entry["is_online"]
        name_product = entry["name_product"]
    map_id = entry["id_registers_map"]
    return Device(
        entry["id"],
        entry["id_device"],
        entry["id_product"],
        entry["product_serial"],
        entry["name"],
        is_online,
        name_product,
        map_id,
        transport,
        device_info=deepcopy(entry.get("device_info")),
        register_map=apply_register_overrides(map_id, deepcopy(register_map)),
        mac=entry.get("mac"),
    )


def retain_local_metadata(
    devices: list[dict[str, Any]], cached_devices: list[dict[str, Any]]
) -> None:
    """Keep local backup data when refreshing the same physical module in Cloud."""

    def identity(entry):
        return (
            entry.get("id_device"),
            entry.get("product_serial"),
            clean_mac(entry.get("mac")),
        )

    previous = {
        identity(entry): entry.get("device_info") or {} for entry in cached_devices
    }
    for device in devices:
        key = identity(device)
        if not all(key) or key not in previous:
            continue
        info = device.setdefault("device_info", {})
        for field in ("eeprom_backup", "reg_code"):
            if not info.get(field) and (value := previous[key].get(field)):
                info[field] = deepcopy(value)
