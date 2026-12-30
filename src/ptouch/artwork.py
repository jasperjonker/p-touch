"""Draw the monochrome artwork for one object, independent of its position."""

import base64
import io
import math
from typing import NamedTuple

from PIL import Image, ImageDraw, ImageOps

from .codes import linear, matrix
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
    row, caption = linear(item["format"], value)
    module = int(item["module"])
    width = row.width * module
    height = dots(item["height"])
    if not 2 <= module <= 12 or width > dots(500) or not 12 <= height <= dots(36):
        raise ValueError("Adjust the barcode height or module width.")
    result = Image.new("L", (width, height), 255)
    if item.get("caption"):
        label = lettering({"font": "Mono", "size": item.get("captionSize", 6)}, caption)
        if label.width > width or height - label.height < 20:
            raise ValueError("Reduce caption size or increase barcode height.")
        result.paste(label, ((width - label.width) // 2, height - label.height))
        height -= label.height + 5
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
        symbol = matrix(item, value)
        # Never drop to one dot implicitly when a larger payload changes the grid.
        smallest = item.get("smallest", False)
        module = 1 if smallest else dots(item["size"]) // symbol.height
        if not smallest and module < 2:
            minimum = math.ceil(2 * symbol.height / DPM * 10) / 10
            raise ValueError(
                f"Choose Smallest print size or set Max height to at least {minimum:.1f} mm."
            )
        if symbol.width * module > dots(500) or symbol.height * module > dots(36):
            raise ValueError("Reduce the code height.")
        tile = symbol.resize(
            (symbol.width * module, symbol.height * module), Image.Resampling.NEAREST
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
