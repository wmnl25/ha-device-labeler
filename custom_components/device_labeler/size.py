"""Work out the size of the label in the printer."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import CONF_FICHERO_HEIGHT, CONF_HEIGHT, CONF_LENGTH, SIZE_DEFAULTS

DOTS_PER_MM = 8  # 203 dpi
_NIIMBOT_HEAD = 96  # dots across; the D110 cannot print higher than 12 mm
_NIIMBOT_LENGTH = (80, 1600)  # the Niimbot action accepts up to 1600 dots
_FICHERO_HEAD = 384


@dataclass(frozen=True)
class LabelSize:
    """Print area in dots, with the text running along the width."""

    width: int
    height: int
    source: str  # "roll" or "settings"

    @property
    def dots(self) -> tuple[int, int]:
        return self.width, self.height


def _roll_mm(hass: HomeAssistant, printer_id: str) -> tuple[float, float] | None:
    """Return the size of the roll that the Niimbot integration recognized."""
    for entity in er.async_entries_for_device(er.async_get(hass), printer_id):
        state = hass.states.get(entity.entity_id)
        # Only the label SKU sensor has its own barcode as state. If they differ,
        # the size still belongs to the previous roll.
        if state is None or state.state != state.attributes.get("barcode"):
            continue
        try:
            sides = (
                float(state.attributes["label_width_mm"]),
                float(state.attributes["label_height_mm"]),
            )
        except (KeyError, TypeError, ValueError):
            continue
        if min(sides) > 0:
            return max(sides), min(sides)
    return None


def label_size(hass: HomeAssistant, domain: str, printer_id: str, options: dict) -> LabelSize:
    """Return the print area for this printer."""

    def setting(key: str) -> float:
        return float(options.get(key) or SIZE_DEFAULTS[key])

    if domain != "niimbot":
        return LabelSize(
            _FICHERO_HEAD, round(setting(CONF_FICHERO_HEIGHT) * DOTS_PER_MM), "settings"
        )
    roll = _roll_mm(hass, printer_id)
    length, height = roll or (setting(CONF_LENGTH), setting(CONF_HEIGHT))
    shortest, longest = _NIIMBOT_LENGTH
    return LabelSize(
        max(shortest, min(longest, round(length * DOTS_PER_MM))),
        min(_NIIMBOT_HEAD, round(height * DOTS_PER_MM)),
        "roll" if roll else "settings",
    )
