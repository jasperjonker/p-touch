"""Compose the preview and the USB raster from the same monochrome pixels."""
import base64
import io
from pathlib import Path
import sys
from typing import NamedTuple

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps
from printer import DPM, TAPE, FEED

sys.path.insert(0, str(Path(__file__).resolve().parent / "vendor"))
import barcode
import segno


def png(image):
    output = io.BytesIO()
    image.save(output, "PNG", dpi=(360, 360))
    return base64.b64encode(output.getvalue()).decode("ascii")


def dots(mm):
    return round(float(mm) * DPM)


def font_for(item, scale):
    family = item.get("font", "Sans")
    if family not in ("Sans", "Serif", "Mono"):
        raise ValueError("Choose an installed typeface.")
    style = ("Bold" if item.get("bold") else "") + ("Italic" if item.get("italic") else "")
    file = f"/usr/share/fonts/liberation-{family.lower()}-fonts/Liberation{family}-{style or 'Regular'}.ttf"
    return ImageFont.truetype(file, max(5, min(600, round(item["size"] * 5)) * scale))


def lettering(item, value, scale=1):
    font = font_for(item, scale)
    style = dict(font=font, align=item.get("align", "center"), spacing=dots(item.get("spacing", .3))*scale)
    box = ImageDraw.Draw(Image.new("1", (1, 1))).multiline_textbbox((0, 0), value, **style)
    x, y, right, bottom = map(round, box)
    if right-x > dots(500)*scale or bottom-y > 2000*scale:
        raise ValueError("Shorten the text or reduce the font size.")
    tile = Image.new("L", (max(1, right-x+4), max(1, bottom-y+4)), 255)
    ImageDraw.Draw(tile).multiline_text((2-x, 2-y), value, fill=0, **style)
    bounds = ImageOps.invert(tile).getbbox()
    if not bounds:
        raise ValueError("Enter label text.")
    tile = tile.crop(bounds)
    if item.get("underline"):
        thickness = max(1, font.size // 18)
        tile = ImageOps.expand(tile, (0, 0, 0, thickness * 2), 255)
        ImageDraw.Draw(tile).rectangle((0, tile.height-thickness, tile.width, tile.height), fill=0)
    return tile


def bars(item, value):
    sym = item["format"]
    if sym not in ("code128", "code39", "ean13", "ean8", "upca"):
        raise ValueError("Unsupported barcode.")
    if not value.isascii() or not value.isprintable() or len(value) > 160:
        raise ValueError("Use up to 160 printable ASCII characters for a linear barcode.")
    n = {"ean13":13, "ean8":8, "upca":12}.get(sym)
    if n and (not value.isdigit() or len(value) not in (n-1, n)):
        raise ValueError(f"Enter {n-1} digits, or {n} including the check digit.")
    if sym == "code39" and any(ch not in "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-. $/+%" for ch in value):
        raise ValueError("Use uppercase letters, digits or Code 39 punctuation.")
    obj = barcode.get(sym, value, options={"add_checksum":False} if sym == "code39" else {})
    caption = obj.get_fullcode()
    if n and len(value) == n and caption != value:
        raise ValueError(f"Incorrect check digit. Expected {caption[-1]}.")
    pattern = "0"*12 + obj.build()[0] + "0"*12
    module = int(item["module"])
    width = len(pattern)*module
    height = dots(item["height"])
    if width > dots(500) or height < 12:
        raise ValueError("Adjust the barcode height or module width.")
    result = Image.new("L", (width, height), 255)
    if item.get("caption"):
        label = lettering(dict(font="Mono", size=item.get("captionSize", 6)), caption)
        if label.width > width or height - label.height < 20:
            raise ValueError("Reduce caption size or increase barcode height.")
        result.paste(label, ((width-label.width)//2, height-label.height))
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
            raise ValueError("Increase QR size or shorten the content. Use at least two dots per module.")
        pixels = bytes(0 if c else 255 for row in qr.matrix_iter() for c in row)
        tile = Image.frombytes("L", (size, size), pixels).resize((size*scale,)*2, Image.Resampling.NEAREST)
    elif kind == "image":
        raw = base64.b64decode(item["data"], validate=True)
        with Image.open(io.BytesIO(raw), formats=["PNG"]) as im:
            if max(im.size) > 1800:
                raise ValueError("Image too large.")
            w = dots(item["size"])
            h = max(1, round(im.height*w/im.width))
            if h > dots(500):
                raise ValueError("Reduce image width.")
            gray = im.convert("L").resize((w*scale, h*scale), Image.Resampling.LANCZOS)
            tile = gray.point(lambda p: 0 if p < item["threshold"] else 255)
    elif kind in ("line", "box"):
        w, h = dots(item["size"]), dots(item["height"])
        stroke = max(1, dots(item["stroke"]))
        tile = Image.new("L", (w, stroke if kind == "line" else h), 255)
        ImageDraw.Draw(tile).rectangle((0, 0, tile.width-1, tile.height-1), outline=0, width=stroke)
    else:
        raise ValueError("Unknown object type.")
    if item.get("reverse"):
        tile = ImageOps.invert(ImageOps.expand(tile, 4*scale, 255))
    if item.get("rotation"):
        tile = tile.rotate(-item["rotation"], expand=True, fillcolor=255)
    return tile


def fine_tile(item, tile, fitted_size):
    # Render curves from the source at 720 dpi. Keep code modules on exact boundaries.
    target = (tile.width*2, tile.height)
    if item["kind"] in ("text", "image"):
        source = dict(item, size=fitted_size) if fitted_size else item
        return tile_for(source, scale=2).resize(target, Image.Resampling.LANCZOS)
    return tile.resize(target, Image.Resampling.NEAREST)


class Layout(NamedTuple):
    length: int
    left: int
    top: int
    room: int
    border: int
    gap: int
    total: int
    tiles: list
    sizes: list


def measure(doc, width):
    paper, printable, _ = TAPE[width]
    items = doc["items"]
    if len(items) > 40:
        raise ValueError("Up to 40 objects fit in one design.")
    border = max(1, dots(.22)) if doc.get("border") else 0
    inset = border + 4 if border else 0
    gap = dots(doc.get("gap", 1))
    left = FEED + inset + dots(doc.get("margin", 1))
    top = (paper-printable)//2 + inset
    room = printable - inset*2
    row = doc["layout"] == "row"
    tiles, sizes = [], []
    for i in items:
        if i["kind"] == "text" and i.get("fit"):
            # Search half-point steps. Reserve a little space around the glyphs.
            lo, hi = 2, 240
            best = None
            while lo <= hi:
                step = (lo + hi) // 2
                try:
                    candidate = tile_for(dict(i, size=step / 2))
                except ValueError:
                    hi = step - 1
                    continue
                max_w = dots(doc["length"] or 500) - 2*left
                if candidate.height <= room*.88 and candidate.width <= max_w:
                    best = candidate, step / 2
                    lo = step + 1
                else:
                    hi = step - 1
            if not best:
                raise ValueError("Enter text that fits the label.")
            tile, size = best
        else:
            tile, size = tile_for(i), None
        tiles.append(tile)
        sizes.append(size)
    total = sum(t.width for t in tiles) + gap * (len(tiles)-1)
    needed = total if row else max((tile.width + (0 if item.get("pinX") else max(0, dots(item.get("x", 0))))
                                   for tile, item in zip(tiles, items)), default=0)
    length = dots(doc["length"]) if doc["length"] else max(dots(12), 2*left+needed)
    if not items and not doc["length"]:
        length = dots(36)
    if length > dots(500) or length < dots(10) or 2*left >= length:
        raise ValueError("Use a label length of 10–500 mm with space for the margins.")
    return Layout(length, left, top, room, border, gap, total, tiles, sizes)


def compose(doc, width, *, batch_length=None, high_res=False):
    paper, printable, _ = TAPE[width]
    items = doc["items"]
    row = doc["layout"] == "row"
    length, left, top, room, border, gap, total, tiles, sizes = measure(doc, width)
    if not doc["length"] and batch_length is not None:
        length = batch_length
    # All geometry remains in 360 dpi units even when feeding twice as many lines.
    scale = 2 if high_res else 1
    canvas = Image.new("L", (length, paper), 255)
    if border:
        pad = (paper-printable)//2
        ImageDraw.Draw(canvas).rectangle((FEED, pad, length-FEED-1, paper-pad-1), outline=0, width=border)
    if high_res:
        canvas = canvas.resize((length*2, paper), Image.Resampling.NEAREST)
    factors = {"start":0, "center":.5, "end":1}
    cursor = round((length-2*left-total)*factors[doc["align"]])
    boxes, errors = [], []
    for index, (item, tile) in enumerate(zip(items, tiles)):
        # Anchor the final, rotated artwork to the usable area on every page.
        if row:
            x = cursor
        elif item.get("pinX"):
            x = round((length - 2*left - tile.width) * factors[item["pinX"]])
        else:
            x = dots(item.get("x", 0))
        vertical = item["vertical"] if row else item.get("pinY")
        y = round((room-tile.height)*factors[vertical]) if vertical else dots(item.get("y", 0))
        cursor += tile.width + gap
        outside = x < 0 or y < 0 or x+tile.width > length-2*left or y+tile.height > room
        if outside:
            if y < 0 or y+tile.height > room:
                errors.append(f"Object {index+1} exceeds the printable height ({room/DPM:.1f} mm). Resize or move it.")
            else:
                errors.append(f"Object {index+1} exceeds the label length. Move it or choose Auto length.")
        boxes.append(dict(x=x+left, y=y+top, w=tile.width, h=tile.height, outside=outside, size=sizes[index]))
        if high_res:
            tile = fine_tile(item, tile, sizes[index])
        area = ((left+x)*scale, top+y, (left+x)*scale+tile.width, top+y+tile.height)
        canvas.paste(ImageChops.darker(canvas.crop(area), tile), area)
    # Protect the quiet zones of codes when objects are positioned by hand.
    for index, (item, box) in enumerate(zip(items, boxes)):
        if item["kind"] not in ("qr", "barcode"):
            continue
        x, y = box["x"], box["y"]
        for other, tile in enumerate(tiles):
            if index == other:
                continue
            dx, dy = x - boxes[other]["x"], y - boxes[other]["y"]
            overlap = (max(0, dx), max(0, dy), min(tile.width, dx+box["w"]), min(tile.height, dy+box["h"]))
            if overlap[0] < overlap[2] and overlap[1] < overlap[3] and tile.crop(overlap).getextrema()[0] < 128:
                errors.append(f"Move other artwork away from code {index+1} to keep it scannable.")
                box["outside"] = True
                break
    mono = canvas.convert("1", dither=Image.Dither.NONE)
    if not ImageOps.invert(mono).getbbox():
        errors.append("Add text, a code or an image to begin.")
    return mono, dict(boxes=boxes, w=length, h=paper, left=left, top=top,
                      room=room, error=errors[0] if errors else "")
