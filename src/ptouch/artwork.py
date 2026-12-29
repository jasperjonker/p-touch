"""Draw the monochrome artwork for one object, independent of its position."""

import base64
import io
from typing import NamedTuple

import barcode
import segno
from PIL import Image, ImageDraw, ImageOps

from .fonts import MissingFont, font_for
from .media import DPM


def dots(mm):
    return round(float(mm) * DPM)


def lettering(item, value, scale=1):
    font = font_for(item, scale)
    style = {
        "font": font,
        "align": item.get("align", "center"),
        "spacing": dots(item.get("spacing", 0.3)) * scale,
    }
    box = ImageDraw.Draw(Image.new("1", (1, 1))).multiline_textbbox((0, 0), value, **style)
    x, y, right, bottom = map(round, box)
    if right - x > dots(500) * scale or bottom - y > 2000 * scale:
        raise ValueError("Shorten the text or reduce the font size.")
    tile = Image.new("L", (max(1, right - x + 4), max(1, bottom - y + 4)), 255)
    ImageDraw.Draw(tile).multiline_text((2 - x, 2 - y), value, fill=0, **style)
    bounds = ImageOps.invert(tile).getbbox()
    if not bounds:
        raise ValueError("Enter label text.")
    tile = tile.crop(bounds)
    if item.get("underline"):
        thickness = max(1, font.size // 18)
        tile = ImageOps.expand(tile, (0, 0, 0, thickness * 2), 255)
        ImageDraw.Draw(tile).rectangle(
            (0, tile.height - thickness, tile.width, tile.height), fill=0
        )
    return tile


def bars(item, value):
    sym = item["format"]
    if sym not in ("code128", "code39", "ean13", "ean8", "upca"):
        raise ValueError("Unsupported barcode.")
    if not value.isascii() or not value.isprintable() or len(value) > 160:
        raise ValueError("Use up to 160 printable ASCII characters for a linear barcode.")
    n = {"ean13": 13, "ean8": 8, "upca": 12}.get(sym)
    if n and (not value.isdigit() or len(value) not in (n - 1, n)):
        raise ValueError(f"Enter {n - 1} digits, or {n} including the check digit.")
    if sym == "code39" and any(
        ch not in "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-. $/+%" for ch in value
    ):
        raise ValueError("Use uppercase letters, digits or Code 39 punctuation.")
    obj = barcode.get(sym, value, options={"add_checksum": False} if sym == "code39" else {})
    caption = obj.get_fullcode()
    if n and len(value) == n and caption != value:
        raise ValueError(f"Incorrect check digit. Expected {caption[-1]}.")
    pattern = "0" * 12 + obj.build()[0] + "0" * 12
    module = int(item["module"])
    width = len(pattern) * module
    height = dots(item["height"])
    if width > dots(500) or height < 12:
        raise ValueError("Adjust the barcode height or module width.")
    result = Image.new("L", (width, height), 255)
    if item.get("caption"):
        label = lettering({"font": "Mono", "size": item.get("captionSize", 6)}, caption)
        if label.width > width or height - label.height < 20:
            raise ValueError("Reduce caption size or increase barcode height.")
        result.paste(label, ((width - label.width) // 2, height - label.height))
        height -= label.height + 5
    row = Image.frombytes("L", (len(pattern), 1), bytes(0 if c == "1" else 255 for c in pattern))
    result.paste(row.resize((width, height), Image.Resampling.NEAREST), (0, 0))
    return result


def tile_for(item, scale=1):
    kind = item["kind"]
    value = item.get("value", "")
    if kind in ("text", "barcode", "qr") and not value.strip():
        raise ValueError("Enter content for the selected object.")
    if kind == "text":
        tile = lettering(item, value, scale)
    elif kind == "barcode":
        tile = bars(item, value)
    elif kind == "qr":
        qr = segno.make_qr(value, error=item.get("ecc", "M"), boost_error=False)
        size = qr.symbol_size()[0]
        scale = dots(item["size"]) // size
        if scale < 2:
            raise ValueError(
                "Increase QR size or shorten the content. Use at least two dots per module."
            )
        pixels = bytes(0 if c else 255 for row in qr.matrix_iter() for c in row)
        tile = Image.frombytes("L", (size, size), pixels).resize(
            (size * scale,) * 2, Image.Resampling.NEAREST
        )
    elif kind == "image":
        raw = base64.b64decode(item["data"], validate=True)
        with Image.open(io.BytesIO(raw), formats=["PNG"]) as im:
            if max(im.size) > 1800:
                raise ValueError("Image too large.")
            w = dots(item["size"])
            h = max(1, round(im.height * w / im.width))
            if h > dots(500):
                raise ValueError("Reduce image width.")
            gray = im.convert("L").resize((w * scale, h * scale), Image.Resampling.LANCZOS)
            tile = gray.point(lambda p: 0 if p < item["threshold"] else 255)
    elif kind in ("line", "box"):
        w, h = dots(item["size"]), dots(item["height"])
        stroke = max(1, dots(item["stroke"]))
        tile = Image.new("L", (w, stroke if kind == "line" else h), 255)
        ImageDraw.Draw(tile).rectangle(
            (0, 0, tile.width - 1, tile.height - 1), outline=0, width=stroke
        )
    else:
        raise ValueError("Unknown object type.")
    if item.get("reverse"):
        tile = ImageOps.invert(ImageOps.expand(tile, 4 * scale, 255))
    if item.get("rotation"):
        tile = tile.rotate(-item["rotation"], expand=True, fillcolor=255)
    return tile


def fine_tile(item, tile, fitted_size):
    # Render curves from the source at 720 dpi. Keep code modules on exact boundaries.
    target = (tile.width * 2, tile.height)
    if item["kind"] in ("text", "image"):
        source = dict(item, size=fitted_size) if fitted_size else item
        return tile_for(source, scale=2).resize(target, Image.Resampling.LANCZOS)
    return tile.resize(target, Image.Resampling.NEAREST)


class Placement(NamedTuple):
    """Coordinates and sizes always use 360 dpi, including for high resolution."""

    item: dict
    tile: Image.Image
    size: float | None
    x: int
    y: int


def fit_text(item, max_width, room):
    """Find the largest half-point size that fits, leaving space above and below."""
    if not item.get("value", "").strip():
        raise ValueError("Enter label text.")
    lo, hi = 2, 240
    best = None
    while lo <= hi:
        step = (lo + hi) // 2
        try:
            candidate = tile_for(dict(item, size=step / 2))
        except MissingFont:
            raise
        except ValueError:
            # Very long text can exceed the drawing limit before it is sized.
            hi = step - 1
            continue
        if candidate.height <= room * 0.88 and candidate.width <= max_width:
            best = candidate, step / 2
            lo = step + 1
        else:
            hi = step - 1
    if best is None:
        raise ValueError("Shorten the text, use wider tape or allow more length.")
    return best
