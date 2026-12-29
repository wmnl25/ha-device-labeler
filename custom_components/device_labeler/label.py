"""Draw a device label as a 1-bit PNG. No Home Assistant imports here."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
import segno

_FONTS = Path(__file__).parent / "fonts"
_REGULAR = "DejaVuSansCondensed.ttf"
_BOLD = "DejaVuSansCondensed-Bold.ttf"
_MONO = "DejaVuSansMono.ttf"

# Sizes for the 96-dot high canvas; larger canvases scale up from this.
_BASE_HEIGHT = 96
_MIN_SIZE = 10
_START_SIZES = [24, 22, 18, 15, 13, 11, 10]


@dataclass(frozen=True)
class Line:
    """One line of text; `short` is used when `text` would become too small."""

    field: str
    text: str
    short: str = ""


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(_FONTS / name), size)


def _fit(line: Line, start: int, minimum: int, width: int):
    """Return text and font that fit in `width`, shortening as a last resort."""
    name = {"name": _BOLD, "mac": _MONO, "ieee": _MONO}.get(line.field, _REGULAR)
    if line.short and _font(name, max(minimum, start - 3)).getlength(line.text) > width:
        line = Line(line.field, line.short)
    size = start
    while size > minimum and _font(name, size).getlength(line.text) > width:
        size -= 1
    font = _font(name, size)
    text = line.text
    if font.getlength(text) > width:
        while len(text) > 1 and font.getlength(text.rstrip() + "…") > width:
            text = text[:-1]
        text = text.rstrip() + "…"
    return text, font


def _qr_layout(qr_text: str, size: tuple[int, int]):
    """Return the QR matrix, dots per module and where the text can start."""
    width, height = size
    margin = round(4 * height / _BASE_HEIGHT)
    matrix = segno.make(qr_text, error="l", micro=False, boost_error=False).matrix
    module = min(width, height) - 2 * margin
    module //= len(matrix)
    # The QR code needs a white border of four modules.
    return matrix, module, margin + (len(matrix) + 4) * module


def qr_fits(qr_text: str, size: tuple[int, int], has_text: bool) -> bool:
    """Return whether a readable QR code leaves enough room for the text."""
    _, module, text_left = _qr_layout(qr_text, size)
    # One dot per module (0.125 mm) cannot be scanned.
    return module >= 2 and (not has_text or size[0] - text_left >= size[0] * 0.4)


def render_label(lines: list[Line], qr_text: str | None, size: tuple[int, int]) -> bytes:
    """Return the label as PNG bytes."""
    width, height = size
    scale = height / _BASE_HEIGHT
    margin = round(4 * scale)
    # Mode "1" makes Pillow draw text without grey edges.
    image = Image.new("1", size, 1)
    draw = ImageDraw.Draw(image)
    draw.fontmode = "1"

    left = margin
    if qr_text:
        matrix, module, text_left = _qr_layout(qr_text, size)
        top = (height - len(matrix) * module) // 2
        for row, cells in enumerate(matrix):
            for col, dark in enumerate(cells):
                if dark:
                    x, y = left + col * module, top + row * module
                    draw.rectangle((x, y, x + module - 1, y + module - 1), fill=0)
        left = text_left

    if lines:
        row_height = (height - 2 * margin) / len(lines)
        start = _START_SIZES[min(len(lines), len(_START_SIZES)) - 1]
        start = round(min(start * scale, row_height * 0.85))
        minimum = min(start, round(_MIN_SIZE * scale))
        for index, line in enumerate(lines):
            text, font = _fit(line, start, minimum, width - left - margin)
            y = margin + row_height * (index + 0.5)
            draw.text((left, y), text, font=font, fill=0, anchor="lm")

    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
