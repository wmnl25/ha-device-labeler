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


def _sizes(count: int, height: int) -> tuple[int, int]:
    """Return the start and minimum font size for this number of lines."""
    scale = height / _BASE_HEIGHT
    row_height = (height - 2 * round(4 * scale)) / count
    start = round(min(_START_SIZES[min(count, len(_START_SIZES)) - 1] * scale, row_height * 0.85))
    # High labels keep a small minimum, so that an address fits next to the QR code.
    return start, min(start, round(_MIN_SIZE * min(scale, 1.5)))


def _wrap_name(lines: list[Line], width: int, height: int) -> list[Line]:
    """Split a long name over two lines if that makes it larger or complete."""
    if not lines or lines[0].field != "name" or " " not in lines[0].text:
        return lines
    name, words = lines[0].text, lines[0].text.split()
    halves = [(" ".join(words[:i]), " ".join(words[i:])) for i in range(1, len(words))]
    measure = _font(_BOLD, 20).getlength
    best = min(halves, key=lambda half: max(map(measure, half)))
    text, font = _fit(lines[0], *_sizes(len(lines), height), width)
    split = [_fit(Line("name", half), *_sizes(len(lines) + 1, height), width) for half in best]
    size = min(part[1].size for part in split)
    complete = tuple(part[0] for part in split) == best
    if (text != name and complete) or size > font.size:
        return [Line("name", half) for half in best] + lines[1:]
    return lines


def _qr_layout(qr_text: str, size: tuple[int, int]):
    """Return the QR matrix, dots per module and where the text can start."""
    width, height = size
    margin = round(4 * height / _BASE_HEIGHT)
    matrix = segno.make(qr_text, error="l", micro=False, boost_error=False).matrix
    module = min(width, height) - 2 * margin
    module //= len(matrix)
    # On a high label, keep almost half of the width for the text.
    module = min(module, max(2, int((width * 0.55 - margin) // (len(matrix) + 4))))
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
        lines = _wrap_name(lines, width - left - margin, height)
        row_height = (height - 2 * margin) / len(lines)
        start, minimum = _sizes(len(lines), height)
        fitted = [_fit(line, start, minimum, width - left - margin) for line in lines]
        row_height = min(row_height, 2 * max(font.size for _, font in fitted))
        top = (height - row_height * len(lines)) / 2
        for index, (text, font) in enumerate(fitted):
            y = top + row_height * (index + 0.5)
            draw.text((left, y), text, font=font, fill=0, anchor="lm")

    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
