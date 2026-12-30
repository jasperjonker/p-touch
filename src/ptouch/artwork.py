"""Draw the monochrome artwork for one object, independent of its position."""

import base64
import io
import math
from typing import NamedTuple

from PIL import Image, ImageDraw, ImageOps

from .codes import linear, matrix
from .fonts import MissingFont, check_characters, font_for
from .media import DPM


def dots(mm):
    return round(float(mm) * DPM)


def lettering(item, value, scale=1):
    font = font_for(item, scale)
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    check_characters(font, value)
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


def bars(item, value, scale=1):
    row, caption = linear(item["format"], value, zero_fill=item.get("zeroFill", False))
    module = int(item["module"])
    width = row.width * module
    height = dots(item["height"])
    if not 2 <= module <= 12 or width > dots(500) or not 12 <= height <= dots(36):
        raise ValueError("Adjust the barcode height or module width.")
    result = Image.new("L", (width * scale, height * scale), 255)
    result.info["codeValue"] = caption
    if item.get("caption"):
        caption_font = {"font": "Mono", "size": item.get("captionSize", 6)}
        label = lettering(caption_font, caption)
        if label.width > width or height - label.height < 20:
            raise ValueError("Reduce caption size or increase barcode height.")
        ink = label
        if scale > 1:
            ink = lettering(caption_font, caption, scale).resize(
                (label.width * scale, label.height * scale), Image.Resampling.LANCZOS
            )
        result.paste(ink, ((width - label.width) // 2 * scale, (height - label.height) * scale))
        height -= label.height + 5
    bar_height = height if row.height == 1 else row.height * module
    if bar_height > height:
        raise ValueError("Allow more barcode height, reduce the bar width or hide the caption.")
    result.paste(
        row.resize((width * scale, bar_height * scale), Image.Resampling.NEAREST),
        (0, (height - bar_height) // 2 * scale),
    )
    return result


def embedded_image(data):
    """Decode a bounded copy, rejecting damaged artwork before it reaches the editor."""
    try:
        raw = base64.b64decode(data, validate=True)
        with Image.open(io.BytesIO(raw), formats=["PNG"]) as im:
            if max(im.size) > 1800 or getattr(im, "n_frames", 1) != 1:
                raise ValueError("Use a static PNG up to 1800 pixels on each side.")
            return im.convert("L")
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise ValueError(
            "Invalid embedded image. Use a static PNG up to 1800 pixels per side."
        ) from exc


def _check_area(width, height):
    if min(width, height) > dots(36) or max(width, height) > dots(500) or min(width, height) < 1:
        raise ValueError("Reduce the artwork to the printable area on the tape.")


def tile_for(item, scale=1):
    kind = item["kind"]
    value = item.get("value", "")
    if kind == "text" and item.get("allowBlank") and not value.strip():
        return Image.new("L", (1, 1), 255)
    if kind in ("text", "barcode", "qr") and not value.strip():
        raise ValueError("Enter content for the selected object.")
    if kind == "text":
        tile = lettering(item, value, scale)
    elif kind == "barcode":
        tile = bars(item, value, scale)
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
        with embedded_image(item["data"]) as im:
            w = dots(item["size"])
            h = (
                dots(item["imageHeight"])
                if item.get("imageHeight")
                else max(1, round(im.height * w / im.width))
            )
            _check_area(w, h)
            gray = im.resize((w * scale, h * scale), Image.Resampling.LANCZOS)
            tile = gray.point(lambda p: 0 if p < item["threshold"] else 255)
    elif kind in ("line", "box"):
        w, h = dots(item["size"]), dots(item["height"])
        stroke = max(1, dots(item["stroke"]))
        if kind == "line" and not item.get("points"):
            h = stroke
        _check_area(w, h)
        tile = Image.new("L", (w, h), 255)
        draw = ImageDraw.Draw(tile)
        if item.get("points"):
            points = [(round(px * (w - 1)), round(py * (h - 1))) for px, py in item["points"]]
            if item.get("closed"):
                points.append(points[0])
            draw.line(points, fill=0, width=stroke, joint="curve")
        else:
            draw.rectangle((0, 0, w - 1, h - 1), outline=0, width=stroke)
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


def fit_text(item, max_width, room, *, fits=None):
    """Find the largest half-point size that fits, leaving space above and below."""
    if not item.get("value", "").strip():
        raise ValueError("Enter label text.")
    minimum = item.get("minSize", 1)
    lo, hi = max(2, math.ceil(minimum * 2)), min(240, math.floor(item.get("maxSize", 120) * 2))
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
        if (
            candidate.height <= room * 0.88
            and candidate.width <= max_width
            and (fits is None or fits(candidate))
        ):
            best = candidate, step / 2
            lo = step + 1
        else:
            hi = step - 1
    if best is None:
        if fits is not None:
            raise ValueError(
                f"Text cannot fit at {minimum:g} pt. Move it away from locked artwork or codes, "
                "or allow more space."
            )
        raise ValueError(
            f"Text cannot fit at {minimum:g} pt. Shorten it, use wider tape or allow more length."
        )
    return best
