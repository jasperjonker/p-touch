"""Versioned portable projects. A document holds intent, never a printer or pending job."""

import json
import math
import os
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from tempfile import NamedTemporaryFile

from .artwork import embedded_image
from .codes import BARS, MATRIX
from .media import TAPE
from .tabular import identifier, read_local, valid_id, validate_snapshot
from .templates import SLOTS

FORMAT = "ptouch-labels"
VERSION = 1
MAX_PROJECT = 32 * 1024 * 1024
ALIGN = ("start", "center", "end")
DOCUMENT_KEYS = {
    "items",
    "name",
    "layout",
    "gap",
    "align",
    "margin",
    "length",
    "border",
    "template",
    "tapeWidth",
    "copies",
    "page",
    "quality",
    "selectedId",
    "batch",
    "cut",
    "material",
    "review",
    "fields",
    "isTemplate",
    "snap",
    "guides",
}
KINDS = {"text", "image", "qr", "barcode", "line", "box"}


@contextmanager
def atomic_output(path, *, limit=None, binary=False):
    """Never truncate the previous good file, even if serialization or a write fails."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with NamedTemporaryFile(
            "wb" if binary else "w",
            encoding=None if binary else "utf-8",
            dir=path.parent,
            delete=False,
        ) as stream:
            temp = Path(stream.name)
            yield stream
            stream.flush()
            if limit and stream.tell() > limit:
                raise ValueError("This project exceeds 32 MB. Reduce the artwork or data first.")
            os.fsync(stream.fileno())
        temp.replace(path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def save_png(path, image):
    if Path(path).suffix.casefold() != ".png":
        raise ValueError("Choose a .png filename for the preview.")
    with atomic_output(path, binary=True) as stream:
        image.save(stream, format="PNG", dpi=(360, 360))


def write_json(path, data, *, limit=None):
    with atomic_output(path, limit=limit) as stream:
        json.dump(data, stream, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _require(condition, reason="Invalid project data."):
    if not condition:
        raise ValueError(reason)


def _number(value, low, high):
    return type(value) in (int, float) and low <= value <= high and math.isfinite(value)


def _string(value, length):
    return isinstance(value, str) and len(value) <= length and "\x00" not in value


def _validate_item(item):
    kind = item["kind"]
    _require(kind in KINDS and valid_id(item["id"]), "Unknown object or invalid identifier.")
    _require(_string(item.get("fieldHint", ""), 1024))
    _require(item.get("role", "") in ("", "serial", "serialQR", "deviceName"))
    _require(_string(item.get("value", ""), 8192), "Shorten the content of this object.")
    for key, low, high in (
        ("x", -500, 500),
        ("y", -500, 500),
        ("size", 0.05, 500),
        ("height", 0.05, 500),
        ("imageHeight", 0.05, 500),
        ("stroke", 0.01, 36),
        ("spacing", 0, 36),
        ("threshold", 0, 255),
        ("module", 1, 12),
        ("captionSize", 1, 120),
        ("minSize", 1, 120),
        ("maxSize", 1, 120),
    ):
        _require(key not in item or _number(item[key], low, high), f"Invalid {key} in the project.")
    for key in ("sourceId", "group", "field"):
        _require(not item.get(key) or valid_id(item[key]))
    for key in ("vertical", "pinX", "pinY"):
        _require(not item.get(key) or item[key] in ALIGN)
    _require(item.get("rotation", 0) in (0, 90, 180, 270))
    _require(item.get("align", "center") in ("left", "center", "right"))
    _require(item.get("font", "Sans") in ("Sans", "Serif", "Mono"))
    if kind == "barcode":
        _require(item["format"] in BARS and type(item["module"]) is int)
    elif kind == "qr":
        _require(item.get("format", "qr") in {"qr", *MATRIX})
    if kind in ("barcode", "text", "qr"):
        _require("value" in item)
    if kind in ("line", "box"):
        _require("stroke" in item)
    if "points" in item:
        points = item["points"]
        _require(kind == "line" and isinstance(points, list) and 2 <= len(points) <= 512)
        _require(
            all(
                isinstance(point, list) and len(point) == 2 and all(_number(x, 0, 1) for x in point)
                for point in points
            )
        )
    if item.get("linked"):
        _require(kind in ("text", "qr", "barcode") and valid_id(item.get("sourceId")))
    _require(item.get("ecc", "M") in ("L", "M", "Q", "H"))
    _require(type(item.get("version", 0)) is int)
    for key in (
        "bold",
        "italic",
        "fit",
        "linked",
        "locked",
        "reverse",
        "caption",
        "smallest",
        "underline",
        "allowBlank",
        "zeroFill",
        "closed",
    ):
        _require(key not in item or type(item[key]) is bool)
    if kind == "image":
        _require(
            "threshold" in item and _string(item["data"], 16 * 1024 * 1024),
            "Invalid embedded image.",
        )
        embedded_image(item["data"]).close()
    if kind != "barcode":
        _require("size" in item)
    if kind in ("box", "line", "barcode"):
        _require("height" in item)
    if "numbering" in item:
        number = item["numbering"]
        _require(isinstance(number, dict))
        _require(all(_string(number[k], 8192) for k in ("before", "after", "start")))
        _require(
            number["start"].isascii() and number["start"].isdigit() and len(number["start"]) <= 12
        )
        _require(type(number["end"]) is int and 0 <= number["end"] < 10**12)
        _require(type(number["step"]) is int and 1 <= number["step"] < 10**12)
        _require(
            abs(number["end"] - int(number["start"])) // number["step"] < 500,
            "Choose up to 500 labels per batch.",
        )


def identify(doc):
    """Add identities to older documents once. Never rebind an existing link by position."""
    for item in doc["items"]:
        if "id" not in item:
            item["id"] = identifier()
    for item in doc["items"]:
        if item.get("linked") and not item.get("sourceId"):
            for source in doc["items"]:
                if source["kind"] == "text" and (
                    item.get("role") != "serialQR" or source.get("role") == "serial"
                ):
                    item["sourceId"] = source["id"]
                    break
    return doc


def portable(design):
    """Copy a validated design, omitting machine-local and transient state."""
    try:
        doc = identify(deepcopy({k: v for k, v in design.items() if k in DOCUMENT_KEYS}))
        _require(_string(doc.setdefault("name", ""), 1024))
        for flag in ("border", "quality", "isTemplate", "snap", "guides"):
            _require(flag not in doc or type(doc[flag]) is bool)
        _require(doc.get("selectedId", "") == "" or valid_id(doc["selectedId"]))
        _require(doc["layout"] in ("free", "row") and doc["align"] in ALIGN)
        _require(
            doc["tapeWidth"] in TAPE and type(doc["tapeWidth"]) is int,
            "Select the intended tape width.",
        )
        _require(_number(doc["length"], 0, 500))
        _require(_number(doc["margin"], 0, 40) and _number(doc["gap"], 0, 50))
        _require(type(doc["copies"]) is int and 1 <= doc["copies"] <= 20)
        _require(type(doc.get("page", 0)) is int and 0 <= doc.get("page", 0) < 2000)
        _require(isinstance(doc["items"], list) and len(doc["items"]) <= 40)
        for item in doc["items"]:
            item.setdefault("vertical", "center")
            _validate_item(item)
        sources = {i["id"] for i in doc["items"] if i["kind"] == "text" and not i.get("linked")}
        _require(
            all(not i.get("linked") or i["sourceId"] in sources for i in doc["items"]),
            "This project has a missing or circular text link.",
        )
        _require(
            len({i["id"] for i in doc["items"]}) == len(doc["items"]),
            "Duplicate object identifiers.",
        )
        if "template" in doc:
            layout = doc["template"]
            _require(layout["kind"] in ("wrap", "flag", "panel", "faceplate", "punchdown"))
            _require(len(doc["items"]) == 1 and doc["items"][0]["kind"] == "text")
            if layout["kind"] in SLOTS:
                _require(
                    type(layout["count"]) is int
                    and 1 <= layout["count"] <= 96
                    and "pitch" in layout
                )
            else:
                _require(
                    "diameter" in layout
                    and ("face" if layout["kind"] == "flag" else "overlap") in layout
                )
            for key in ("repeat", "literal"):
                _require(key not in layout or type(layout[key]) is bool)
            for key in ("pitch", "count", "diameter", "overlap", "face"):
                _require(key not in layout or _number(layout[key], 0, 500))
        if "batch" in doc:
            batch = doc["batch"]
            validate_snapshot(batch)
            _require(
                _string(batch.get("source", ""), 1024) and _string(batch.get("sheet", ""), 255)
            )
            doc["batch"] = {
                k: v
                for k, v in batch.items()
                if k in ("columns", "rows", "source", "sheet", "key", "copiesField")
            }
        if "fields" in doc:
            _require(isinstance(doc["fields"], list) and len(doc["fields"]) <= 64)
            _require(all(valid_id(c["id"]) and _string(c["name"], 120) for c in doc["fields"]))
        if "review" in doc:
            review = doc["review"]
            _require(
                all(_string(review.get(key, ""), 1024) for key in ("generator", "version", "sheet"))
            )
            _require(
                isinstance(review["issues"], list)
                and all(_string(s, 2048) for s in review["issues"])
            )
            _require(type(review["accepted"]) is bool and _string(review["source"], 1024))
        if "cut" in doc:
            cut = doc["cut"]
            _require(cut["mode"] in ("full", "half", "pair", "group", "chain", "manual"))
            _require(type(cut.get("interval", 2)) is int and 1 <= cut.get("interval", 2) <= 255)
            _require(type(cut.get("mirror", False)) is bool)
        _require(doc.get("material", "auto") in ("auto", "standard", "flexible"))
        return doc
    except (KeyError, TypeError, AttributeError, RecursionError, OverflowError, IndexError) as exc:
        raise ValueError("This project is incomplete or damaged.") from exc


def load_project(path):
    try:
        project = json.loads(read_local(path, MAX_PROJECT).decode("utf-8-sig"))
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("Cannot read this project. Open a complete .ptouch file.") from exc
    if not isinstance(project, dict) or project.get("format") != FORMAT:
        raise ValueError("Choose a P-touch Labels project.")
    if type(project.get("version")) is not int or project["version"] != VERSION:
        raise ValueError(
            "Unsupported project version. Open it with the matching version of P-touch Labels."
        )
    return portable(project.get("design"))


def save_project(path, design):
    project = {"format": FORMAT, "version": VERSION, "design": portable(design)}
    write_json(path, project, limit=MAX_PROJECT)
