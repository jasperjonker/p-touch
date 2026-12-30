"""Build a simple design and lay out templates with physical dimensions.

The editor stores just one editable source ID for a wrap, flag or panel.
Repeats are laid out here after resolving numbering for the current label.
"""

import math
import re

from .artwork import Placement, dots, fit_text, tile_for
from .media import DPM


def simple_document(text="P-Touch", length=0):
    """Shared defaults for the editor, command line, and new text presets."""
    item = {
        "kind": "text",
        "x": 0,
        "y": 0,
        "rotation": 0,
        "vertical": "center",
        "value": text,
        "font": "Sans",
        "size": 12,
        "bold": True,
        "italic": False,
        "fit": True,
        "align": "center",
        "spacing": 0.3,
    }
    return {
        "name": "",
        "items": [item],
        "layout": "row",
        "gap": 1,
        "align": "center",
        "margin": 1,
        "length": length,
        "border": False,
    }


def _distance(template, key, low, high):
    value = template.get(key)
    if type(value) not in (int, float) or not low <= value <= high:
        raise ValueError(f"Choose a {key} between {low} and {high} mm.")
    return value


def _length(mm):
    if not 10 <= mm <= 500:
        raise ValueError("Adjust the template to produce a label between 10 and 500 mm long.")
    return dots(mm)


def _art(item, available, room):
    if available <= 0:
        raise ValueError("Allow more space for text or reduce the margins.")
    if item.get("fit"):
        return fit_text(item, available, room)
    tile = tile_for(item)
    if tile.width > available or tile.height > room:
        raise ValueError("Reduce the font size or turn on automatic fitting.")
    return tile, None


def _centered(item, tile, size, center, room):
    return Placement(item, tile, size, round(center - tile.width / 2), (room - tile.height) // 2)


def _wrap(item, options, manual, left, room):
    diameter = _distance(options, "diameter", 3, 150)
    overlap = _distance(options, "overlap", 5, 100)
    recommended = math.ceil(math.pi * diameter + overlap)
    length = _length(manual or recommended)
    warning = ""
    if manual and manual < recommended:
        warning = f"Use at least {recommended} mm for the selected diameter and overlap."
    # The overlap already includes the leading margin. The ID reads along the cable.
    start = max(left, dots(overlap))
    available = length - start - left
    item = dict(item, rotation=270)
    tile, size = _art(item, available, room)
    gap = dots(1)
    count = (available + gap) // (tile.width + gap) if options.get("repeat") else 1
    placements = [
        _centered(item, tile, size, start + (i + 0.5) * available / count, room)
        for i in range(count)
    ]
    return length, placements, warning


def _flag(item, options, left, room):
    diameter = _distance(options, "diameter", 3, 150)
    face = _distance(options, "face", 5, 200)
    gap = math.ceil(math.pi * diameter)
    length = _length(2 * face + gap)
    # Center each face independently of the blank band that hugs the cable.
    available = (length - dots(gap)) // 2 - left
    tile, size = _art(item, available, room)
    first = _centered(item, tile, size, left + available / 2, room)
    second = first._replace(x=length - first.x - tile.width)
    return length, [first, second], ""


SLOTS = ("panel", "faceplate", "punchdown")


def _panel(item, options, left, room):
    pitch = _distance(options, "pitch", 2, 100)
    count = options.get("count")
    if type(count) is not int or not 1 <= count <= 96:
        raise ValueError("Choose between 1 and 96 ports.")
    length = _length(pitch * count)
    # Multiline values are literal slot names. A missing cell must not shift later ports.
    if options.get("literal") or "\n" in item["value"] or options["kind"] != "panel":
        values = item["value"].split("\n")
        if len(values) > count:
            raise ValueError(f"Allow at least {len(values)} positions or remove extra lines.")
        ports = [
            (index, dict(item, value=value)) for index, value in enumerate(values) if value.strip()
        ]
        if not ports:
            raise ValueError("Enter at least one position on the strip.")
    else:
        match = re.fullmatch(r"(.*?)([0-9]+)", item["value"])
        if not match or len(match[2]) > 12:
            raise ValueError(
                "End the first port ID with 1 to 12 digits, such as P-01, or use one line per port."
            )
        prefix, digits = match.groups()
        first = int(digits)
        ports = [
            (i, dict(item, value=f"{prefix}{first + i:0{len(digits)}d}")) for i in range(count)
        ]
    # Preserve center-to-center pitch across the entire strip, including a
    # change in digit count. Avoid accumulating a fraction of a dot per port.
    available = math.floor(pitch * DPM) - 2 * left - 1
    if available <= 0:
        raise ValueError("Increase the port spacing or reduce the end margins.")
    if item.get("fit"):
        size = min(fit_text(port, available, room)[1] for _, port in ports)
        ports = [(i, dict(port, size=size, fit=False)) for i, port in ports]
    else:
        size = None
    placements = []
    for i, port in ports:
        tile, _ = _art(port, available, room)
        placements.append(_centered(port, tile, size, (i + 0.5) * pitch * DPM, room))
    return length, placements, ""


def template_layout(doc, left, room):
    """Return the finished cut length, placed artwork and any fit warning."""
    if len(doc["items"]) != 1 or doc["items"][0]["kind"] != "text":
        raise ValueError("These templates need exactly one text object.")
    item = dict(doc["items"][0], rotation=0)
    options = doc["template"]
    match options["kind"]:
        case "wrap":
            return _wrap(item, options, doc["length"], left, room)
        case "flag":
            return _flag(item, options, left, room)
        case "panel" | "faceplate" | "punchdown":
            return _panel(item, options, left, room)
        case _:
            raise ValueError("Choose a cable wrap, flag or patch panel.")
