"""Compose the preview and the Brother print image from one layout."""

import base64
import io
from typing import NamedTuple

from PIL import Image, ImageChops, ImageDraw, ImageOps

from .artwork import Placement, dots, fine_tile, fit_text, tile_for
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


def resolve_links(items):
    """Resolve linked QR/barcode values, even in designs loaded without the editor."""
    first = next((i for i in items if i["kind"] == "text"), None)
    serial = next((i for i in items if i["kind"] == "text" and i.get("role") == "serial"), None)
    for item in items:
        if item.get("linked"):
            source = serial if item.get("role") == "serialQR" else first
            if source is None:
                raise ValueError(
                    "The linked code lost its source. Undo the deletion or unlink the code and check its value."
                )
            item = dict(item, value=source["value"])
        yield item


def measure(doc, width, batch_length=None):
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
    tiles = []
    for item in items:
        if item["kind"] == "text" and item.get("fit"):
            tile, size = fit_text(item, dots(doc["length"] or 500) - 2 * left, room)
        else:
            tile, size = tile_for(item), None
        tiles.append((item, tile, size))

    total = sum(tile.width for _, tile, _ in tiles) + gap * (len(tiles) - 1)
    if doc["length"]:
        length = dots(doc["length"])
    elif batch_length is not None:
        length = batch_length
    elif not items:
        length = dots(36)
    else:
        needed = (
            total
            if row
            else max(
                tile.width + (0 if item.get("pinX") else max(0, dots(item.get("x", 0))))
                for item, tile, _ in tiles
            )
        )
        length = max(dots(12), 2 * left + needed)
    if length > dots(500) or length < dots(10) or 2 * left >= length:
        raise ValueError("Use a label length of 10–500 mm with space for the margins.")

    factors = {"start": 0, "center": 0.5, "end": 1}
    cursor = round((length - 2 * left - total) * factors[doc["align"]])
    parts = []
    for item, tile, size in tiles:
        # Align the final rotated artwork, not the unrotated input dimensions.
        if row:
            x = cursor
        elif item.get("pinX"):
            x = round((length - 2 * left - tile.width) * factors[item["pinX"]])
        else:
            x = dots(item.get("x", 0))
        vertical = item["vertical"] if row else item.get("pinY")
        y = round((room - tile.height) * factors[vertical]) if vertical else dots(item.get("y", 0))
        cursor += tile.width + gap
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


def compose(doc, width, *, batch_length=None, high_res=False):
    paper, printable, _ = TAPE[width]
    length, left, top, room, border, parts, warning = measure(doc, width, batch_length)
    scale = 2 if high_res else 1
    canvas = Image.new("L", (length, paper), 255)
    if border:
        pad = (paper - printable) // 2
        ImageDraw.Draw(canvas).rectangle(
            (FEED, pad, length - FEED - 1, paper - pad - 1), outline=0, width=border
        )
    if high_res:
        canvas = canvas.resize((length * 2, paper), Image.Resampling.NEAREST)
    boxes, errors = [], []
    for index, (item, tile, size, x, y) in enumerate(parts):
        outside = x < left or y < 0 or x + tile.width > length - left or y + tile.height > room
        if outside:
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
        if high_res:
            tile = fine_tile(item, tile, size)
        area = (x * scale, top + y, x * scale + tile.width, top + y + tile.height)
        canvas.paste(ImageChops.darker(canvas.crop(area), tile), area)
    if doc.get("template"):
        boxes = [_template_box(boxes)]
    elif overlap := _protect_codes(parts, boxes):
        errors.append(overlap)
    mono = canvas.convert("1", dither=Image.Dither.NONE)
    if not ImageOps.invert(mono).getbbox():
        errors.append("Add text, a code or an image to begin.")
    return mono, {
        "boxes": boxes,
        "w": length,
        "h": paper,
        "left": left,
        "top": top,
        "room": room,
        "error": errors[0] if errors else "",
        "warning": warning,
    }
