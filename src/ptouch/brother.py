"""Read an editable copy of a Brother LBX. Never extract files or follow external links."""

import io
import math
import re
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

from defusedxml.ElementTree import fromstring
from PIL import Image

from .artwork import dots, lettering, tile_for
from .codes import BARS, DATABAR, RETAIL_DIGITS, linear
from .design import png
from .media import DPM, FEED, TAPE
from .project import portable
from .tabular import check_archive, identifier, read_local
from .templates import simple_document

POINT = 25.4 / 72
PROTOCOLS = {
    "QRCODE": "qr",
    "QR": "qr",
    "MICROQR": "microqr",
    "MICROQRCODE": "microqr",
    "DATAMATRIX": "datamatrix",
    "PDF417": "pdf417",
    "MICROPDF417": "micropdf417",
    "AZTEC": "aztec",
    "CODE128": "code128",
    "CODE39": "code39",
    "CODE93": "code93",
    "EAN13": "ean13",
    "EAN8": "ean8",
    "UPCA": "upca",
    "ITF": "itf",
    "CODABAR": "codabar",
}


def distance(value):
    match = re.fullmatch(r"([+-]?(?:\d+\.?\d*|\.\d+))(pt|mm)?", str(value))
    if not match:
        raise ValueError("Unknown measurement in the Brother file.")
    mm = float(match[1]) * (1 if match[2] == "mm" else POINT)
    if not math.isfinite(mm) or abs(mm) > 5000:
        raise ValueError("Invalid measurement in the Brother file.")
    return mm


def attrs(obj, tag):
    child = obj.find(tag)
    return child.attrib if child is not None else {}


def enabled(value):
    return str(value).lower() in ("true", "1", "yes", "on")


def _text(obj, issues):
    face, ext = attrs(obj, ".//logFont"), attrs(obj, ".//fontExt")
    name = face.get("name", "Unknown")
    lower = name.lower()
    family = "Sans"
    if any(word in lower for word in ("courier", "mono", "consolas")):
        family = "Mono"
    elif any(word in lower for word in ("times", "georgia", "serif")) and "sans" not in lower:
        family = "Serif"
    if lower != f"liberation {family.lower()}":
        issues.append(f"Font {name} replaced with Liberation {family}. Check the text width.")
    if len(obj.findall("stringItem")) > 1:
        issues.append("Mixed formatting converted to one style per text object.")
    if enabled(attrs(obj, "textStyle").get("vertical")):
        issues.append("Vertical writing was converted to horizontal text.")
    if ext.get("effect", "NOEFFECT") != "NOEFFECT" or enabled(ext.get("strikeout")):
        issues.append("Text effects or strikethrough were omitted.")
    size = distance(ext.get("size", "12pt")) / POINT
    if not 1 <= size <= 120:
        issues.append(f"Adjusted {size:g} pt text to the available font size range.")
    align = attrs(obj, "textAlign").get("horizontalAlignment", "LEFT").lower()
    return {
        "kind": "text",
        "font": family,
        "size": round(max(1, min(120, size)), 3),
        "bold": int(face.get("weight", 400)) >= 600,
        "italic": enabled(face.get("italic")),
        "underline": enabled(ext.get("underline")),
        "fit": False,
        "spacing": 0.3,
        "align": align if align in ("left", "center", "right") else "left",
    }


def _code(obj, w, h, issues):
    style = attrs(obj, "barcodeStyle")
    protocol = re.sub(r"[^A-Z0-9]", "", style.get("protocol", "").upper())
    if protocol == "RSS":
        style = attrs(obj, "rssStyle")
        sym = {"RSSExpandedStacked": "databar-stacked", "RSSExpanded": "databar-expanded"}.get(
            style.get("model")
        )
        if not sym:
            raise ValueError("Unsupported RSS barcode subtype.")
        issues.append(
            "GS1 DataBar uses a 14-digit GTIN with application identifier (01). Check the identifier, column layout, caption and scan."
        )
    elif protocol not in PROTOCOLS:
        raise ValueError(f"Unsupported barcode format {protocol or 'unknown'}.")
    else:
        sym = PROTOCOLS[protocol]
    issues.append("Codes were re-encoded. Check each value, the white space and a printed scan.")
    fill = enabled(style.get("zeroFill"))
    pad = (
        fill
        and sym in RETAIL_DIGITS
        and style.get("lengths") == str(RETAIL_DIGITS[sym])
        and not enabled(style.get("autoLengths"))
        and enabled(style.get("checkDigit"))
    )
    if pad:
        issues.append(
            f"{protocol} uses leading zeros to reach {RETAIL_DIGITS[sym]} digits before the check digit. Verify the encoded value."
        )
    elif fill:
        issues.append("Automatic padding could not be interpreted. Check the leading zeros.")
    height = round(max(1, min(36, h)), 3)
    if sym in BARS:
        caption_size = 6
        module = max(2, min(12, round(distance(style.get("barWidth", "0.6pt")) * DPM)))
        try:
            row, encoded = linear(sym, obj.findtext("data", "") or "", zero_fill=pad)
        except ValueError:
            pass  # Report invalid data against the resulting editable object.
        else:
            # Reserve the full quiet zone even when the original hid its margins.
            fit = max(2, dots(w) // row.width)
            if sym in DATABAR:
                for step in range(12, 5, -1):
                    caption_size = step / 2
                    headroom, minimum = dots(h), 0
                    if enabled(style.get("humanReadable")):
                        label = lettering({"font": "Mono", "size": caption_size}, encoded)
                        headroom -= label.height + 5
                        minimum = label.width
                    module = max(2, min(12, fit, headroom // row.height))
                    if row.width * module >= minimum and row.height * module <= headroom:
                        break
            elif fit < module:
                issues.append(
                    f"{protocol} bar width reduced from {module} to {fit} dots to fit its box with clear space."
                )
                module = fit
        return {
            "kind": "barcode",
            "zeroFill": pad,
            "format": sym,
            "height": height,
            "module": module,
            "caption": enabled(style.get("humanReadable")),
            "captionSize": caption_size,
        }
    qr = attrs(obj, "qrcodeStyle")
    ecc = {"7%": "L", "15%": "M", "25%": "Q", "30%": "H"}.get(qr.get("eccLevel"), "M")
    version = qr.get("version", "")
    return {
        "kind": "qr",
        "format": sym,
        "size": height,
        "version": int(version) if version.isdigit() else 0,
        "ecc": ecc,
    }


def _image(obj, archive, w, h, issues):
    filename = attrs(obj, "imageStyle").get("fileName", "")
    if not re.fullmatch(r"[^/\\:]+", filename) or filename not in archive.namelist():
        raise ValueError("Missing embedded artwork. External image paths are never opened.")
    raw = archive.read(filename)
    with Image.open(io.BytesIO(raw), formats=["BMP", "TIFF", "PNG", "JPEG", "GIF"]) as im:
        if im.width * im.height > 16_000_000:
            raise ValueError("Image is larger than 16 megapixels.")
        im.thumbnail((1600, 1600))
        rgba = im.convert("RGBA")
        gray = Image.new("L", im.size, 255)
        gray.paste(im.convert("L"), mask=rgba.getchannel("A"))
    issues.append("Check image cropping, scale and black-and-white conversion.")
    return {"kind": "image", "size": w, "imageHeight": h, "threshold": 150, "data": png(gray)}


def _polyline(obj, w, h, shape):
    origin = attrs(obj, "polyStyle/polyOrgPos")
    x, y, width, height = [distance(origin[k]) for k in ("x", "y", "width", "height")]
    coords = attrs(obj, "polyStyle/polyLinePoints").get("points", "").split()
    if (
        shape not in ("LINE", "POLYLINE", "POLYGON")
        or not 2 <= len(coords) <= 512
        or min(width, height) <= 0
    ):
        raise ValueError("The line segments need redrawing.")
    points = []
    for pair in coords:
        a, b = pair.split(",")
        px, py = (distance(a) - x) / width, (distance(b) - y) / height
        if not (0 <= px <= 1 and 0 <= py <= 1):
            raise ValueError("Drawing points extend outside the original box.")
        points.append([round(px, 6), round(py, 6)])
    return {
        "kind": "line",
        "size": w,
        "height": h,
        "points": points,
        "closed": shape == "POLYGON",
        "stroke": max(0.08, distance(attrs(obj, "objectStyle/pen").get("widthX", "0.5pt"))),
    }


def _artwork(obj, archive, w, h, rotation, issues):
    if rotation % 180:
        w, h = h, w
    match obj.tag:
        case "text":
            return _text(obj, issues)
        case "barcode":
            return _code(obj, w, h, issues)
        case "image":
            return _image(obj, archive, w, h, issues)
        case "rect" | "frame" | "rectangle":
            if obj.tag == "frame" or attrs(obj, "rectStyle").get("shape") == "ROUNDRECTANGLE":
                issues.append("Decorative or rounded frame converted to a plain rectangle.")
            stroke = distance(attrs(obj, "objectStyle/pen").get("widthX", "0.5pt"))
            return {"kind": "box", "size": w, "height": h, "stroke": max(0.08, stroke)}
        case "line" | "poly":
            shape = attrs(obj, "polyStyle").get("shape", "LINE")
            if shape != "LINE" or min(w, h) > 1.5:
                issues.append("Check the vertices and stroke of the converted line drawing.")
                return _polyline(obj, w, h, shape)
            stroke = max(0.08, min(w, h))
            return {
                "kind": "line",
                "size": max(w, h),
                "height": stroke,
                "stroke": stroke,
                "rotation": (rotation + (90 if h > w else 0)) % 360,
            }
        case _:
            raise ValueError(f"Unsupported {obj.tag} object.")


def _object(obj, archive, width, length, portrait, issues):
    style = attrs(obj, "objectStyle")
    expanded = attrs(obj, "objectStyle/expanded")
    x, y, w, h = [distance(style[key]) for key in ("x", "y", "width", "height")]
    if not (0 <= w <= 500 and 0 <= h <= 500 and -490 <= x <= 500 and -490 <= y <= 500):
        raise ValueError("Object is outside the 500 mm drawing area.")
    w, h = max(w, 0.08), max(h, 0.08)
    rotation = int(float(style.get("angle", 0))) % 360
    if rotation % 90:
        raise ValueError("Only quarter-turn rotations are supported.")
    if portrait:
        x, y, w, h = y, max(0, TAPE[width][0] / DPM - x - w), h, w
        rotation = (rotation + 270) % 360
    if style.get("flip", "NONE") != "NONE":
        issues.append("Check the flipped artwork. Object flips are unsupported.")
    if style.get("anchor", "TOPLEFT") != "TOPLEFT":
        issues.append("Check the position of objects with a nonstandard anchor.")
    if attrs(obj, "objectStyle/brush").get("style", "NULL") != "NULL":
        issues.append("Check filled objects. Background fills were omitted.")
    if any("number" in e.tag.lower() for e in obj.iter()):
        issues.append("Recreate the numbering range before printing the series.")
    item = {
        "id": identifier(),
        "value": obj.findtext("data", "") or "",
        "rotation": rotation,
        "locked": expanded.get("lock", "0") not in ("0", "false", ""),
        "vertical": "center",
    }
    item.update(_artwork(obj, archive, w, h, rotation, issues))
    if len(item["value"]) > 8192:
        raise ValueError("Object content is too long.")
    # Brother positions a text box. The renderer positions the cropped ink inside it.
    if item["kind"] == "text" and item["value"].strip():
        try:
            tile = tile_for(item)
        except ValueError as exc:
            issues.append(str(exc))
        else:
            align = attrs(obj, "textAlign")
            x += max(0, w - tile.width / DPM) * {"CENTER": 0.5, "RIGHT": 1}.get(
                align.get("horizontalAlignment"), 0
            )
            y += max(0, h - tile.height / DPM) * {"CENTER": 0.5, "BOTTOM": 1}.get(
                align.get("verticalAlignment"), 0
            )
    paper, printable, _ = TAPE[width]
    x -= FEED / DPM
    y -= ((paper - printable) // 2) / DPM
    # Distinct printer models round fractional margins differently.
    item.update(x=round(0 if -0.25 < x < 0 else x, 3), y=round(0 if -0.25 < y < 0 else y, 3))
    if item["kind"] in ("line", "box"):
        # Files often use an overlong rule that the original printer clips at the paper edge.
        # Intersect only simple linework with the printable rectangle, never clip type or codes.
        for axis, limit, dimension in (
            (
                "x",
                dots(length or 500) - 2 * FEED,
                "size" if item["rotation"] % 180 == 0 else "height",
            ),
            ("y", printable, "height" if item["rotation"] % 180 == 0 else "size"),
        ):
            start = dots(item[axis])
            end = start + dots(item[dimension])
            if start < 0 or end > limit:
                extent = min(limit, end) - max(0, start)
                if extent <= 0:
                    raise ValueError("Rule outside the printable area.")
                item[axis] = round(max(0, start) / DPM, 4)
                item[dimension] = round(extent / DPM, 4)
                issues.append("Linework extending off the tape was adjusted to the printable edge.")
    if item["kind"] == "text" and not item["value"] and expanded.get("dbMergeFieldStyleName"):
        item["allowBlank"] = True
        issues.append("An empty database text field was kept blank. Review the column mapping.")
    if item["kind"] in ("text", "barcode", "qr"):
        try:
            tile_for(item)
        except ValueError as exc:
            issues.append(f"{expanded.get('objectName') or obj.tag} needs attention. {exc}")
    if field := expanded.get("dbMergeFieldStyleName"):
        item["fieldHint"] = field
    return item, expanded


def _convert(root, sheet, archive, name, count):
    paper = attrs(sheet, "paper")
    width_mm = distance(paper.get("width", ""))
    width = min(TAPE, key=lambda w: abs((3.5 if w == 4 else w) - width_mm))
    if abs((3.5 if width == 4 else width) - width_mm) > 0.6:
        raise ValueError(
            f"This sheet uses {width_mm:.1f} mm media. Choose a 3.5–36 mm TZe tape design."
        )
    length = 0 if enabled(paper.get("autoLength")) else distance(paper.get("height", ""))
    if length and not 10 <= length <= 500:
        raise ValueError("This sheet needs a length outside 10–500 mm.")
    portrait = paper.get("orientation", "landscape").lower() == "portrait"
    doc = dict(
        simple_document(),
        name=Path(name).stem,
        items=[],
        margin=0,
        layout="free",
        length=round(length, 3),
        tapeWidth=width,
        copies=1,
    )
    issues = []
    if count > 1:
        issues.append(
            f"Only this sheet was converted. Open the other {count - 1} sheets separately."
        )
    if portrait:
        issues.append("Portrait objects were rotated onto the tape. Verify orientation.")
    if root.find(".//database") is not None:
        issues.append(
            "Import the companion spreadsheet in Batch and check the field mapping. No external data was read."
        )
    if any("numbering" in e.tag.lower() for e in sheet.iter()):
        issues.append("Recreate the numbering range before printing the series.")
    objects = sheet.find("objects")
    if objects is None or len(objects) > 1000:
        raise ValueError("Missing or oversized Brother object list.")
    links = {}
    for index, obj in enumerate(objects, 1):
        if len(doc["items"]) >= 40:
            issues.append("Only the first 40 supported objects could be converted.")
            break
        try:
            item, meta = _object(obj, archive, width, length, portrait, issues)
        except (ValueError, OSError, KeyError, OverflowError, Image.DecompressionBombError) as exc:
            issues.append(f"Object {index} omitted. {exc}")
            continue
        doc["items"].append(item)
        status = meta.get("linkStatus", "NONE")
        if status != "NONE":
            links.setdefault(meta.get("linkID", ""), []).append((status, item))
    for key, group in links.items():
        sources = [i for status, i in group if status == "PARENT" and i["kind"] == "text"]
        for status, item in group:
            if status == "PARENT":
                continue
            if key and len(sources) == 1 and item["kind"] in ("text", "qr", "barcode"):
                item.update(linked=True, sourceId=sources[0]["id"])
                if item["value"] != sources[0]["value"]:
                    issues.append("A linked value differs from its source. Review the source text.")
            else:
                issues.append(
                    "An ambiguous link became a static value. Reconnect the source before printing."
                )
    if not doc["items"]:
        raise ValueError("No editable objects were found on this sheet. " + " ".join(issues[:2]))
    if length == 0:
        issues.append("Automatic length was recalculated for the PT-P950NW.")
    doc["review"] = {
        "source": name,
        "generator": root.get("generator", "Brother"),
        "version": root.get("version", "unknown"),
        "sheet": sheet.get("name", "Sheet"),
        "issues": list(dict.fromkeys(issues)),
        "accepted": False,
    }
    return portable(doc)


def read_brother(path, sheet=None):
    """Ask which sheet to convert, then return a new project and a review report."""
    try:
        with ZipFile(io.BytesIO(read_local(path, 32 * 1024 * 1024))) as archive:
            check_archive(archive, members=256)
            if archive.getinfo("label.xml").file_size > 4 * 1024 * 1024:
                raise ValueError("The label description is too large.")
            root = fromstring(archive.read("label.xml"), forbid_dtd=True)
            for child in root.iter():
                child.tag = child.tag.split("}")[-1]
            sheets = root.findall("./body/sheet")
            if root.tag != "document" or not sheets:
                raise ValueError("This file does not contain a Brother label sheet.")
            if len(sheets) > 1 and sheet is None:
                return {
                    "sheets": [f"{i}. {s.get('name', 'Sheet')}" for i, s in enumerate(sheets, 1)]
                }
            index = 0 if sheet is None else sheet
            if type(index) is not int or not 0 <= index < len(sheets):
                raise ValueError("Choose a valid label sheet.")
            return _convert(root, sheets[index], archive, Path(path).name, len(sheets))
    except (
        BadZipFile,
        ParseError,
        KeyError,
        RuntimeError,
        NotImplementedError,
        RecursionError,
    ) as exc:
        raise ValueError(
            "Cannot read this Brother document. Choose a complete .lbx archive."
        ) from exc
