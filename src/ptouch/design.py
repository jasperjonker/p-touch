"""Compose the preview and the Brother print image from one layout."""

import base64
import io
import math
from functools import partial
from typing import NamedTuple

from PIL import Image, ImageChops, ImageDraw, ImageOps

from .artwork import Placement, dots, fine_tile, fit_text, tile_for
from .fonts import MissingFont
from .media import DPM, FEED, TAPE
from .templates import template_layout


def png(image):
    output = io.BytesIO()
    image.save(output, "PNG", dpi=(360, 360))
    return base64.b64encode(output.getvalue()).decode("ascii")


class Layout(NamedTuple):
    length: int
    left: int
    top: int
    room: int
    border: int
    placements: list[Placement]
    warning: str = ""


class ObjectError(ValueError):
    """Identify which object needs attention even when no artwork can be drawn."""

    def __init__(self, index, message):
        self.object_index = index
        super().__init__(f"Object {index + 1} • {message}")


def resolve_links(items):
    """Resolve linked QR/barcode values, even in designs loaded without the editor."""
    first = next((i for i in items if i["kind"] == "text"), None)
    serial = next((i for i in items if i["kind"] == "text" and i.get("role") == "serial"), None)
    for index, item in enumerate(items):
        if item.get("linked"):
            if item.get("sourceId"):
                source = next(
                    (i for i in items if i.get("id") == item["sourceId"] and i["kind"] == "text"),
                    None,
                )
            else:
                source = serial if item.get("role") == "serialQR" else first
            if source is None or source.get("linked"):
                raise ObjectError(
                    index,
                    "The linked code lost its source. Undo the deletion or unlink the code and check its value.",
                )
            item = dict(item, value=source["value"])
        yield item


FACTORS = {"start": 0, "center": 0.5, "end": 1}


def _anchored(item, axis, extent, size):
    pin = item.get("pin" + axis.upper())
    return round((extent - size) * FACTORS[pin]) if pin else dots(item.get(axis, 0))


def _fit_row(tiles, flexible, available):
    """Keep fixed artwork and the full quiet zones. Lower a common type ceiling until it fits."""
    if not flexible or sum(tile.width for _, tile, _ in tiles) <= available:
        return
    fixed = sum(tile.width for index, (_, tile, _) in enumerate(tiles) if index not in flexible)
    lo, hi = 2, max(round(tiles[i][2] * 2) for i in flexible)
    best = None
    while lo <= hi:
        cap = (lo + hi) // 2
        trial = {}
        for i in flexible:
            item, tile, size = tiles[i]
            point = min(size, max(cap / 2, math.ceil(item.get("minSize", 1) * 2) / 2))
            trial[i] = item, tile if size == point else tile_for(dict(item, size=point)), point
        if fixed + sum(tile.width for _, tile, _ in trial.values()) <= available:
            best = trial
            lo = cap + 1
        else:
            hi = cap - 1
    if not best:
        raise ObjectError(
            max(flexible, key=lambda i: tiles[i][1].width),
            "The text cannot fit at its minimum size. Allow more length or reduce the gap.",
        )
    for i, part in best.items():
        tiles[i] = part


def _clear(item, obstacles, room, gap, horizontal, tile):
    """Check both axes after rotation and pinning, including the protected code margins."""
    x = _anchored(item, "x", horizontal, tile.width)
    y = _anchored(item, "y", room, tile.height)
    for other, art in obstacles:
        nx = _anchored(other, "x", horizontal, art.width)
        ny = _anchored(other, "y", room, art.height)
        if (
            x + tile.width + gap <= nx
            or nx + art.width + gap <= x
            or y + tile.height + gap <= ny
            or ny + art.height + gap <= y
        ):
            continue
        if other["kind"] == "box" and not other.get("reverse"):
            # An outline can frame a label. Only its strokes occupy space.
            inset = gap + max(1, dots(other["stroke"]))
            if (
                nx + inset <= x
                and x + tile.width <= nx + art.width - inset
                and ny + inset <= y
                and y + tile.height <= ny + art.height - inset
            ):
                continue
        return False
    return True


def _fit_free(item, tiles, horizontal, room, gap, protected):
    obstacles = [
        (other, tile)
        for other, tile, _ in tiles
        if tile is not None and (other.get("locked") or other["kind"] in ("qr", "barcode"))
    ]
    available = horizontal if item.get("pinX") else horizontal - max(0, dots(item.get("x", 0)))
    vertical = room if item.get("pinY") else room - max(0, dots(item.get("y", 0)))
    clear = partial(_clear, item, obstacles, room, gap)
    tile, size = fit_text(
        item, available, vertical, fits=partial(clear, horizontal) if obstacles else None
    )
    if obstacles:
        protected.append((clear, tile))
    return tile, size


def _free_length(tiles, protected, minimum, maximum):
    """Find a compact length without moving centered or end-pinned artwork into fitted text."""
    needed = max(
        tile.width + (0 if item.get("pinX") else max(0, dots(item.get("x", 0))))
        for item, tile, _ in tiles
    )
    low, high = max(needed, minimum), maximum
    # The initial fit was checked at the full extent. Most layouts already fit at
    # their natural size, so only search when pins move into reserved space.
    if all(clear(low, tile) for clear, tile in protected):
        return low
    while low < high:
        mid = (low + high) // 2
        if all(clear(mid, tile) for clear, tile in protected):
            high = mid
        else:
            low = mid + 1
    return low


def measure(doc, width, batch_length=None, *, row_widths=None, draw_fixed=tile_for):
    """Compute all positions in 360 dpi dots. High resolution changes pixels only."""
    paper, printable, _ = TAPE[width]
    items = list(resolve_links(doc["items"]))
    if len(items) > 40:
        raise ValueError("Up to 40 objects fit in one design.")
    border = max(1, dots(0.22)) if doc.get("border") else 0
    inset = border + 4 if border else 0
    left = FEED + inset + dots(doc.get("margin", 1))
    top = (paper - printable) // 2 + inset
    room = printable - inset * 2
    if doc.get("template"):
        length, parts, warning = template_layout(doc, left, room)
        return Layout(length, left, top, room, border, parts, warning)

    gap = dots(doc.get("gap", 1))
    row = doc["layout"] == "row"
    horizontal = (dots(doc["length"]) if doc["length"] else (batch_length or dots(500))) - 2 * left
    flexible = {
        index
        for index, i in enumerate(items)
        if i["kind"] == "text"
        and i.get("fit")
        and not (i.get("allowBlank") and not i.get("value", "").strip())
    }
    tiles = [(item, None, None) for item in items]
    protected = []
    # Measure fixed artwork first, then locked text. Free text must see every obstacle
    # regardless of where it was added in the layer list.
    for index in sorted(
        range(len(items)), key=lambda i: (i in flexible, not items[i].get("locked"))
    ):
        item = items[index]
        try:
            if index in flexible:
                if row:
                    tile, size = fit_text(item, horizontal, room)
                else:
                    tile, size = _fit_free(item, tiles, horizontal, room, gap, protected)
            else:
                tile, size = draw_fixed(item), None
        except MissingFont as exc:
            exc.object_index = index
            raise
        except ValueError as exc:
            raise ObjectError(index, exc) from exc
        tiles[index] = item, tile, size
    if row:
        _fit_row(tiles, flexible, horizontal - gap * (len(tiles) - 1))

    widths = row_widths if row_widths is not None else [tile.width for _, tile, _ in tiles]
    total = sum(widths) + gap * (len(tiles) - 1)
    if doc["length"]:
        length = dots(doc["length"])
    elif batch_length is not None:
        length = batch_length
    elif not items:
        length = dots(36)
    else:
        needed = total if row else _free_length(tiles, protected, dots(12) - 2 * left, horizontal)
        length = max(dots(12), 2 * left + needed)
    if length > dots(500) or length < dots(10) or 2 * left >= length:
        raise ValueError("Use a label length of 10–500 mm with space for the margins.")

    cursor = round((length - 2 * left - total) * FACTORS[doc["align"]])
    parts = []
    for (item, tile, size), cell in zip(tiles, widths, strict=True):
        # Align the final rotated artwork, not the unrotated input dimensions.
        if row:
            x = cursor + (cell - tile.width) // 2
        elif item.get("pinX"):
            x = round((length - 2 * left - tile.width) * FACTORS[item["pinX"]])
        else:
            x = dots(item.get("x", 0))
        vertical = item["vertical"] if row else item.get("pinY")
        y = round((room - tile.height) * FACTORS[vertical]) if vertical else dots(item.get("y", 0))
        cursor += cell + gap
        parts.append(Placement(item, tile, size, x + left, y))
    warning = ""
    if any(item["kind"] == "qr" and item.get("smallest") for item in items):
        warning = "One dot per module can be hard to scan. Test one printed label before printing a batch."
    return Layout(length, left, top, room, border, parts, warning)


def _protect_codes(parts, boxes):
    """Check the clear space around codes against all other artwork."""
    for index, (item, tile, _, x, y) in enumerate(parts):
        if item["kind"] not in ("qr", "barcode"):
            continue
        for other, (_, neighbor, _, nx, ny) in enumerate(parts):
            if index == other:
                continue
            dx, dy = x - nx, y - ny
            overlap = (
                max(0, dx),
                max(0, dy),
                min(neighbor.width, dx + tile.width),
                min(neighbor.height, dy + tile.height),
            )
            if (
                overlap[0] < overlap[2]
                and overlap[1] < overlap[3]
                and neighbor.crop(overlap).getextrema()[0] < 128
            ):
                boxes[index]["outside"] = True
                return f"Move other artwork away from code {index + 1} to keep it scannable."
    return ""


def _template_box(boxes):
    """The repeated ID is a single selectable object in the editor."""
    x, y = min(b["x"] for b in boxes), min(b["y"] for b in boxes)
    return {
        "x": x,
        "y": y,
        "w": max(b["x"] + b["w"] for b in boxes) - x,
        "h": max(b["y"] + b["h"] for b in boxes) - y,
        "outside": any(b["outside"] for b in boxes),
        "size": boxes[0]["size"],
    }


def _overlay(canvas, ink, x, y):
    area = (x, y, x + ink.width, y + ink.height)
    canvas.paste(ImageChops.darker(canvas.crop(area), ink), area)


def _has_type(item):
    return item["kind"] == "text" or (item["kind"] == "barcode" and item.get("caption", False))


def _screen_tile(item, tile, size, target, scale):
    """Redraw type inside its measured box. Preserve the binary edges of other artwork."""
    if _has_type(item):
        if scale == 1:
            return tile.resize(target, Image.Resampling.LANCZOS)
        source = dict(item, size=size) if size else item
        return tile_for(source, scale=scale).resize(target, Image.Resampling.LANCZOS)
    return (
        tile.convert("1", dither=Image.Dither.NONE)
        .resize(target, Image.Resampling.NEAREST)
        .convert("L")
    )


def compose(
    doc,
    width,
    *,
    batch_length=None,
    high_res=False,
    row_widths=None,
    draw_fixed=tile_for,
    screen=False,
):
    paper, printable, _ = TAPE[width]
    length, left, top, room, border, parts, warning = measure(
        doc, width, batch_length, row_widths=row_widths, draw_fixed=draw_fixed
    )
    scale = 2 if high_res else 1
    canvas = Image.new("L", (length, paper), 255)
    if border:
        pad = (paper - printable) // 2
        ImageDraw.Draw(canvas).rectangle(
            (FEED, pad, length - FEED - 1, paper - pad - 1), outline=0, width=border
        )
    # Only the interactive editor needs a second mask. Bound its cost even for
    # long tape, and keep it separate from the dots used for validation and printing.
    display = None
    if screen and length > 0 and any(_has_type(part.item) for part in parts):
        density = max(1, min(8, 4096 // length, math.isqrt(2_000_000 // (length * paper))))
        display = canvas.resize((length * density, paper * density), Image.Resampling.NEAREST)
    if high_res:
        canvas = canvas.resize((length * 2, paper), Image.Resampling.NEAREST)
    boxes, errors = [], []
    for index, (item, tile, size, x, y) in enumerate(parts):
        outside = x < left or y < 0 or x + tile.width > length - left or y + tile.height > room
        if outside:
            display = None
            if y < 0 or y + tile.height > room:
                errors.append(
                    f"Object {index + 1} exceeds the printable height ({room / DPM:.1f} mm). Resize or move it."
                )
            else:
                errors.append(
                    f"Object {index + 1} exceeds the label length. Move it or choose Auto length."
                )
        boxes.append(
            {
                "x": x,
                "y": y + top,
                "w": tile.width,
                "h": tile.height,
                "outside": outside,
                "size": size,
            }
        )
        if item["kind"] in ("qr", "barcode"):
            boxes[-1]["codeValue"] = tile.info.get("codeValue", item.get("value", ""))
        if high_res:
            tile = fine_tile(item, tile, size)
        _overlay(canvas, tile, x * scale, top + y)
        if display is not None:
            target = (tile.width // scale * density, tile.height * density)
            try:
                ink = _screen_tile(item, tile, size, target, density)
            except ValueError:
                # A glyph can exceed the drawing limit only at screen scale.
                # In that case show the original printer dots.
                display = None
            else:
                _overlay(display, ink, x * density, (top + y) * density)
    extra = {"screen": display} if display is not None else {}
    if doc.get("template"):
        # Freeze this exact printed page for manual editing. Retain the measured
        # coordinates before combining repeats into a single selection boundary.
        extra["placements"] = [
            {
                "value": item["value"],
                "size": size if size is not None else item["size"],
                "rotation": item["rotation"],
                "x": round((x - left) / DPM, 3),
                "y": round(y / DPM, 3),
            }
            for item, _, size, x, y in parts
        ]
        boxes = [_template_box(boxes)]
    elif overlap := _protect_codes(parts, boxes):
        errors.append(overlap)
    mono = canvas.convert("1", dither=Image.Dither.NONE)
    if not ImageOps.invert(mono).getbbox():
        errors.append("Add text, a code or an image to begin.")
    return mono, {
        **extra,
        "boxes": boxes,
        "w": length,
        "h": paper,
        "left": left,
        "top": top,
        "room": room,
        "error": errors[0] if errors else "",
        "problemObject": next((i for i, b in enumerate(boxes) if b["outside"]), None),
        "warning": warning,
    }
