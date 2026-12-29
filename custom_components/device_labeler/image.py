"""Show the last printed label."""

from __future__ import annotations

from homeassistant.components.image import ImageEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import DOMAIN, NAME, SIGNAL_PRINTED


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the image."""
    async_add_entities([LastLabelImage(hass, entry)])


class LastLabelImage(ImageEntity):
    """The last label that was sent to a printer; empty after a restart."""

    _attr_content_type = "image/png"
    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "last_label"

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Link the image to the integration's own device."""
        super().__init__(hass)
        self._png: bytes | None = None
        self._attr_unique_id = f"{entry.entry_id}_last_label"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=NAME,
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        """Listen for printed labels."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(self.hass, SIGNAL_PRINTED, self._async_printed)
        )

    @callback
    def _async_printed(self, png: bytes) -> None:
        self._png = png
        self._attr_image_last_updated = dt_util.utcnow()
        self.async_write_ha_state()

    async def async_image(self) -> bytes | None:
        """Return the label."""
        return self._png
