"""Work out the size of the label in the printer."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er

from .const import CONF_FICHERO_HEIGHT, CONF_HEIGHT, CONF_LENGTH, DOMAIN, SIZE_DEFAULTS

_DOTS_PER_MM = 8  # 203 dpi
_NIIMBOT_RANGE = (80, 1600)  # the Niimbot action accepts up to 1600 dots
# Dots across and dots per mm of ESC/POS printers that differ from the standard.
_ESCPOS_STANDARD = (384, _DOTS_PER_MM)
_ESCPOS_HEADS = {"luckjingle_l2": (576, 12)}
_ESCPOS_UNSUPPORTED = ("fichero_label_d11s",)


@dataclass(frozen=True)
class LabelSize:
    """Print area in dots, with the text running along the width."""

    width: int
    height: int
    source: str  # "roll" or "settings"
    dots_per_mm: float = _DOTS_PER_MM
    rotate: int = 0

    @property
    def dots(self) -> tuple[int, int]:
        """Return the size of the picture."""
        return self.width, self.height


def _roll_mm(hass: HomeAssistant, printer_id: str) -> tuple[float, float] | None:
    """Return the width and height of the roll that the Niimbot integration recognized."""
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
            return sides
    return None


def _niimbot_head(entry: ConfigEntry) -> tuple[int, float, bool]:
    """Return dots across, dots per mm and whether labels come out sideways.

    The Niimbot integration knows this for each model. Without an answer, assume
    the smallest printer, so that a label never becomes too wide.
    """
    try:
        meta = entry.runtime_data.device.get_model_meta()
        return (
            int(meta["printheadPixels"]),
            _DOTS_PER_MM if meta["dpi"] == 203 else meta["dpi"] / 25.4,
            meta["printDirection"].value == "left",
        )
    except (AttributeError, KeyError, TypeError, ValueError):
        return 96, _DOTS_PER_MM, True


def label_size(
    hass: HomeAssistant, entry: ConfigEntry, printer_id: str, options: dict
) -> LabelSize:
    """Return the print area for this printer."""

    def setting(key: str) -> float:
        return float(options.get(key) or SIZE_DEFAULTS[key])

    if entry.domain != "niimbot":
        profile = entry.data.get("ble_profile")
        if profile in _ESCPOS_UNSUPPORTED:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="printer_unsupported"
            )
        head, density = _ESCPOS_HEADS.get(profile, _ESCPOS_STANDARD)
        return LabelSize(head, round(setting(CONF_FICHERO_HEIGHT) * density), "settings", density)

    head, density, sideways = _niimbot_head(entry)
    roll = _roll_mm(hass, printer_id)
    across, feed = roll or (setting(CONF_LENGTH), setting(CONF_HEIGHT))
    if sideways:  # small printers: the text runs along the tape
        across, feed = min(across, feed), max(across, feed)
    shortest, longest = _NIIMBOT_RANGE
    across_dots = min(head, longest, round(across * density))
    feed_dots = min(longest, round(feed * density))
    source = "roll" if roll else "settings"
    if sideways or feed_dots > across_dots:
        return LabelSize(max(shortest, feed_dots), across_dots, source, density, 90)
    return LabelSize(across_dots, feed_dots, source, density)
