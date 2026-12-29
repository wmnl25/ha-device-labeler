"""Print one sticker on a LuckPrinter (Fichero) pocket printer.

The ESC/POS integration only knows continuous paper for these printers. This uses
its Bluetooth connection, and adds the commands that find the gap between stickers.
"""

from __future__ import annotations

import asyncio
from io import BytesIO
import logging
from struct import pack
from typing import Any

from PIL import Image, ImageChops

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
_ATTEMPTS = 3
_COVER_OPEN_PAPER_OUT_OR_HOT = 0x56
_PRINT_TIMEOUT = 60


def supports_stickers(entry: ConfigEntry) -> bool:
    """Return whether this ESC/POS entry is a printer with these commands."""
    return entry.data.get("ble_profile") in ("luckprinter_384", "fichero_mini_pocket")


def raster(png: bytes) -> bytes:
    """Convert the label to a GS v 0 picture, in which 1 is black."""
    with Image.open(BytesIO(png)) as image:
        black = ImageChops.invert(image.convert("L")).convert("1", dither=Image.Dither.NONE)
    return b"\x1dv0\x00" + pack("<HH", (black.width + 7) // 8, black.height) + black.tobytes()


async def async_print_sticker(hass: HomeAssistant, entry: ConfigEntry, png: bytes) -> None:
    """Print the label and move on to the next sticker.

    A weak connection is tried again, but only while nothing has been sent to print.
    """
    try:
        from custom_components.escpos_printer.capabilities.ble_profiles import (  # noqa: PLC0415
            get_ble_profiles,
        )
        from custom_components.escpos_printer.printer.ble_transport import (  # noqa: PLC0415
            BLE_ERRORS,
            open_ble_printer,
        )

        lock = entry.runtime_data.adapter._lock  # noqa: SLF001
    except (ImportError, AttributeError) as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="stickers_incompatible"
        ) from err

    picture = await hass.async_add_executor_job(raster, png)
    profiles = await hass.async_add_executor_job(get_ble_profiles)
    for attempt in range(1, _ATTEMPTS + 1):
        printing = False
        try:
            async with (
                lock,
                open_ble_printer(
                    hass,
                    entry.data["bt_mac"],
                    float(entry.data.get("timeout", 20)),
                    profiles[entry.data["ble_profile"]],
                ) as link,
            ):
                status = await link.query(
                    b"\x10\xff\x40", lambda data: len(data) == 1 and data[0] < 0x80
                )
                if status[0] & _COVER_OPEN_PAPER_OUT_OR_HOT:
                    raise HomeAssistantError(
                        translation_domain=DOMAIN, translation_key="printer_not_ready"
                    )
                printing = True
                await _async_send(link, picture)
                return
        except BLE_ERRORS as err:
            _LOGGER.warning(
                "Sticker attempt %d failed %s: %r",
                attempt,
                "while printing" if printing else "before printing",
                err,
            )
            if printing or attempt == _ATTEMPTS:
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="printer_unreachable"
                ) from err
            await asyncio.sleep(1)


async def _async_send(link: Any, picture: bytes) -> None:
    """Send one sticker and wait until the printer reports that it is done."""
    await link.write(b"\x10\xff\x84\x00")  # paper with gaps
    await asyncio.sleep(0.1)
    await link.write(b"\x10\xff\xf1\x03")  # start
    await link.write(bytes(12))  # wake up
    await link.write(b"\x1f\x11\x51")  # line up with the sticker
    await link.write(picture)
    await asyncio.sleep(0.5)
    await link.write(b"\x1d\x0c")  # go to the next gap
    await link.write(b"\x1f\x11\x50")  # move the sticker out to tear it off
    await link.request(
        b"\x10\xff\xf1\x45", lambda data: data.startswith((b"\xaa", b"OK")), _PRINT_TIMEOUT
    )
