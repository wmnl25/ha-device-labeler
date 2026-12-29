"""Read the label fields of a device from the registries."""

from __future__ import annotations

import re

from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar, device_registry as dr

from .label import Line

_MAC = re.compile(r"(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}", re.IGNORECASE)
_IEEE = re.compile(r"0x([0-9a-f]{16})(?![0-9a-f])", re.IGNORECASE)


def _mac(device: dr.DeviceEntry) -> str:
    for wanted in (dr.CONNECTION_NETWORK_MAC, dr.CONNECTION_BLUETOOTH):
        for kind, value in sorted(device.connections):
            if kind == wanted and _MAC.fullmatch(value):
                return value.replace("-", ":").upper()
    return ""


def _ieee(device: dr.DeviceEntry) -> str:
    for kind, value in device.connections:  # ZHA
        digits = re.sub(r"[^0-9a-f]", "", value.lower())
        if kind == dr.CONNECTION_ZIGBEE and len(digits) == 16:
            return f"0x{digits}"
    for identifier in device.identifiers:  # Zigbee2MQTT: ("mqtt", "zigbee2mqtt_0x…")
        for part in identifier[1:]:
            if match := _IEEE.search(str(part)):
                return f"0x{match[1].lower()}"
    return ""


def device_name(device: dr.DeviceEntry) -> str:
    """Return the name the user sees."""
    return device.name_by_user or device.name or device.id


def label_lines(hass: HomeAssistant, device: dr.DeviceEntry, fields: list[str]) -> list[Line]:
    """Return the selected fields that have a value."""
    area = ar.async_get(hass).async_get_area(device.area_id) if device.area_id else None
    values = {
        "name": device_name(device),
        "area": area.name if area else "",
        "model": device.model or device.model_id or "",
        "manufacturer": device.manufacturer or "",
        "mac": _mac(device),
        "ieee": _ieee(device),
        "firmware": device.sw_version or "",
    }
    return [
        Line(field, text, (device.model_id or "") if field == "model" else "")
        for field in fields
        if (text := " ".join(str(values.get(field, "")).split()))
    ]
