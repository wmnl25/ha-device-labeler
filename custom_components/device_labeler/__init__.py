"""Print a label for any Home Assistant device."""

from __future__ import annotations

import asyncio
from base64 import b64encode
import logging
from pathlib import Path
import re

import aiohttp
import voluptuous as vol

from homeassistant.components.frontend import add_extra_js_url, remove_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.network import NoURLAvailableError, get_url
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .const import (
    ATTR_DEVICE_ID,
    ATTR_PREVIEW,
    CONF_BASE_URL,
    CONF_FICHERO_PAPER,
    CONF_FIELDS,
    CONF_PRINTER,
    CONF_QR,
    CONF_SHORTENER_TOKEN,
    CONF_SHORTENER_URL,
    DEFAULT_FIELDS,
    DOMAIN,
    NAME,
    PAPER_STICKERS,
    PRINTER_DOMAINS,
    SERVICE_PRINT,
    SIGNAL_PRINTED,
)
from .device_info import device_name, label_lines
from .label import qr_fits, render_label
from .size import LabelSize, label_size
from .stickers import async_print_sticker, supports_stickers

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.IMAGE]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
_STATIC_URL = f"/{DOMAIN}/device-labeler.js"
_SHORT_LINK = re.compile(r"HTTPS?://[^/]+/[0-9A-Z]+")

PRINT_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): vol.All(cv.ensure_list, [cv.string], vol.Length(min=1)),
        vol.Optional(CONF_PRINTER): cv.string,
        vol.Optional(ATTR_PREVIEW, default=False): cv.boolean,
    }
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the action and serve the button script."""
    lock = asyncio.Lock()

    async def handle_print(call: ServiceCall) -> ServiceResponse:
        async with lock:  # one Bluetooth job at a time
            return await _async_print(hass, call)

    hass.services.async_register(
        DOMAIN,
        SERVICE_PRINT,
        handle_print,
        schema=PRINT_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    script = Path(__file__).parent / "frontend" / "device-labeler.js"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(_STATIC_URL, str(script), False)]
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Load the button on every frontend page."""
    if entry.title == "Device Labeler":  # the name before 0.4.0
        hass.config_entries.async_update_entry(entry, title=NAME)
    integration = await async_get_integration(hass, DOMAIN)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    url = f"{_STATIC_URL}?v={integration.version}&printer={entry.options[CONF_PRINTER]}"
    add_extra_js_url(hass, url)
    entry.async_on_unload(lambda: remove_extra_js_url(hass, url))
    entry.async_on_unload(entry.add_update_listener(_async_options_changed))
    return True


async def _async_options_changed(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload, so the button knows the new default printer."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload; the button is removed by the unload callback."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


def _printer_entry(hass: HomeAssistant, printer_id: str) -> ConfigEntry:
    """Return the entry of the supported integration that owns the printer."""
    if printer := dr.async_get(hass).async_get(printer_id):
        # `config_entry_id` replaces `primary_config_entry` in newer versions.
        entry_id = getattr(printer, "config_entry_id", None) or printer.primary_config_entry
        entry = hass.config_entries.async_get_entry(entry_id) if entry_id else None
        if entry and entry.domain in PRINTER_DOMAINS:
            return entry
    raise ServiceValidationError(
        translation_domain=DOMAIN, translation_key="printer_not_found"
    )


async def _qr_text(hass: HomeAssistant, options: dict, device_id: str) -> tuple[str | None, str]:
    """Return the QR content and a warning, if any."""
    base = options.get(CONF_BASE_URL)
    if not base:
        try:
            base = get_url(hass, prefer_external=True)
        except NoURLAvailableError:
            return None, "no_url"
    url = f"{base.rstrip('/')}/config/devices/device/{device_id}"

    shortener, token = options.get(CONF_SHORTENER_URL), options.get(CONF_SHORTENER_TOKEN)
    if not shortener or not token:
        return url, ""
    try:
        async with async_get_clientsession(hass).post(
            f"{shortener.rstrip('/')}/api/shorten",
            json={"url": url},
            headers={"Authorization": f"Bearer {token}"},
            allow_redirects=False,
            timeout=aiohttp.ClientTimeout(total=8),
        ) as response:
            if response.status not in (200, 201):
                raise ValueError(f"HTTP {response.status}")
            short = (await response.json())["shortUrl"]
    except (aiohttp.ClientError, TimeoutError, ValueError, KeyError, TypeError) as err:
        _LOGGER.warning("Short link failed, using the full URL: %s", err)
        return url, "shortener_failed"
    # Upper case lets the QR code use the more compact alphanumeric mode.
    upper = str(short).upper()
    return (upper if _SHORT_LINK.fullmatch(upper) else str(short)), ""


async def _send(
    hass: HomeAssistant,
    call: ServiceCall,
    printer_entry: ConfigEntry,
    printer: str,
    png: bytes,
    size: LabelSize,
    options: dict,
) -> None:
    """Hand the finished picture to the integration that owns the printer."""
    domain = printer_entry.domain
    if (
        domain != "niimbot"
        and options.get(CONF_FICHERO_PAPER) == PAPER_STICKERS
        and supports_stickers(printer_entry)
    ):
        await async_print_sticker(hass, printer_entry, png)
        return
    width, height = size.dots
    picture = "data:image/png;base64," + b64encode(png).decode()
    if domain == "niimbot":
        service = "print"
        data = {
            "payload": [
                {
                    "type": "dlimg",
                    "url": picture,
                    "x": 0,
                    "y": 0,
                    "xsize": width,
                    "ysize": height,
                }
            ],
            "width": width,
            "height": height,
            "rotate": size.rotate,
        }
    else:
        service = "print_image"
        data = {"image": picture, "image_width": width, "dither": "threshold"}
    await hass.services.async_call(
        domain,
        service,
        data,
        blocking=True,
        context=call.context,
        target={"device_id": printer},
    )


async def _async_print(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    """Print, or only draw, a label for each device."""
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if not entries:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_loaded")
    options = dict(entries[0].options)
    printer = call.data.get(CONF_PRINTER) or options[CONF_PRINTER]
    printer_entry = _printer_entry(hass, printer)
    size = label_size(hass, printer_entry, printer, options)

    # Check every device first, so a typo does not stop a batch halfway.
    registry = dr.async_get(hass)
    jobs = []
    for device_id in call.data[ATTR_DEVICE_ID]:
        if not (device := registry.async_get(device_id)):
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="device_not_found",
                translation_placeholders={"device_id": device_id},
            )
        jobs.append((device, label_lines(hass, device, options.get(CONF_FIELDS, DEFAULT_FIELDS))))

    labels = []
    for device, lines in jobs:
        qr, warning = (
            await _qr_text(hass, options, device.id) if options.get(CONF_QR) else (None, "")
        )
        if qr and not await hass.async_add_executor_job(qr_fits, qr, size.dots, bool(lines)):
            qr, warning = None, "qr_too_big"
        if not lines and not qr:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="empty_label",
                translation_placeholders={"name": device_name(device)},
            )
        png = await hass.async_add_executor_job(render_label, lines, qr, size.dots)
        if not call.data[ATTR_PREVIEW]:
            await _send(hass, call, printer_entry, printer, png, size, options)
            async_dispatcher_send(hass, SIGNAL_PRINTED, png)
        labels.append(
            {
                "device_id": device.id,
                "name": device_name(device),
                "printed": not call.data[ATTR_PREVIEW],
                "warning": warning,
                "width_mm": round(size.width / size.dots_per_mm, 1),
                "height_mm": round(size.height / size.dots_per_mm, 1),
                "size_source": size.source,
                "image": "data:image/png;base64," + b64encode(png).decode(),
            }
        )
    return {"labels": labels} if call.return_response else None
