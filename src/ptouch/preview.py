"""Render editor previews incrementally and ignore obsolete requests."""

import math

from PIL import Image, ImageOps

from .design import ObjectError, compose, measure, png
from .finishing import check_cut, check_material, describe
from .jobs import numbered, plan_part
from .media import DPM, PROFILE, supports_high_res


def _mask(image):
    mask = Image.new("LA", image.size)
    mask.putalpha(ImageOps.invert(image.convert("L")))
    return png(mask)


def _editable(doc, width, high_res):
    """Keep a failed fit draggable. The diagnostic artwork is never used for export or printing."""
    try:
        return compose(doc, width, high_res=high_res, screen=True)
    except ObjectError as error:
        index = error.object_index
        item = doc["items"][index]
        if doc["layout"] != "free" or item["kind"] != "text" or not item.get("fit"):
            raise
        items = list(doc["items"])
        items[index] = dict(item, fit=False, size=item.get("minSize", 1))
        try:
            image, info = compose(dict(doc, items=items), width, high_res=high_res)
        except ValueError:
            raise error from None
        info["boxes"][index]["outside"] = True
        info["problemObject"] = index
        info["error"] = f"{error} Showing the minimum size for editing."
        return image, info


def compact_option(doc, width, info):
    """Offer a smaller automatic text label without changing the preview or job."""
    if (
        doc.get("length")
        or doc.get("template")
        or doc.get("review")
        or doc.get("batch")
        or doc["layout"] != "row"
        or len(doc["items"]) != 1
        or info["w"] < PROFILE.driver_feed_mm * DPM
    ):
        return None
    item = doc["items"][0]
    if (
        item["kind"] != "text"
        or not item.get("fit")
        or item.get("maxSize", 120) < 120
        or any(item.get(k) for k in ("field", "numbering", "linked", "locked", "rotation"))
    ):
        return None
    current = info["boxes"][0].get("size")
    if not current:
        return None
    # Respect the designer's minimum. Scale the suggestion with the current type on wide tape.
    cap = max(12, math.floor(current / 2), math.ceil(item.get("minSize", 1) * 2) / 2)
    if cap >= current:
        return None
    try:
        shorter = measure(dict(doc, items=[dict(item, maxSize=cap)]), width)
    except ValueError:
        return None
    if shorter.length < PROFILE.driver_feed_mm * DPM or shorter.length > info["w"] * 0.9:
        return None
    return {"size": shorter.placements[0].size, "w": shorter.length}


class Preview:
    def __init__(self):
        self.series = None
        self.current = None

    def _select(self, doc):
        if self.series is None or self.series.doc != doc:
            self.series = numbered(doc)
        return self.series

    def render(self, request, schedule, send):
        self.current = request["id"]
        width = request["width"]
        series = self._select(request["doc"])
        device = request.get("device") or {}
        high_res = bool(
            request.get("quality") and device.get("width") == width and supports_high_res(device)
        )
        steps = series.measure_batch(width) if series else iter(())

        checked = 0

        def advance():
            nonlocal checked
            if request["id"] != self.current:
                return False
            try:
                if next(steps, False):
                    checked += 1
                    total = 2 * len(series.values)
                    if total >= 80 and (checked == 1 or checked % 20 == 0):
                        send(
                            "progress",
                            {
                                "id": self.current,
                                "percent": min(99, round(100 * checked / total)),
                            },
                        )
                    return True
                if series:
                    image, info = series.render(
                        request.get("page", 0), width, high_res, screen=True
                    )
                else:
                    image, info = _editable(request["doc"], width, high_res)
                display = info.pop("screen", None)
                if request["doc"].get("cut", {}).get("mirror"):
                    image = ImageOps.mirror(image)
                    if display is not None:
                        display = ImageOps.mirror(display)
                    for box in info["boxes"]:
                        box["x"] = info["w"] - box["x"] - box["w"]
                try:
                    if info["error"]:
                        raise ValueError(info["error"])
                    # A valid design can be queued or proofed while a different cassette
                    # is loaded. Device constraints apply again when preparing a real job.
                    part = plan_part(dict(request, copies=request.get("copies", 1)), width)
                    if not series and (offer := compact_option(part.doc, width, info)):
                        info["compact"] = offer
                    if device.get("width") == width:
                        try:
                            check_material(part.doc, device.get("media"))
                            check_cut(part.doc.get("cut", {}).get("mode"), device.get("media"))
                        except ValueError as exc:
                            info["printBlocked"] = str(exc)
                    info["plan"] = {
                        "count": part.count,
                        "feedNote": PROFILE.feed_note(info["w"]),
                        "cuts": [f.cut for f in part.finishing],
                        "quantities": part.quantities,
                        "description": describe(part.finishing),
                        "page": part.series.label(request.get("page", 0)) if part.series else "",
                        "pages": len(part.pages),
                    }
                except ValueError as exc:
                    info["blocked"] = str(exc)
                    info["problemRow"] = getattr(exc, "row", None)
                if display is not None:
                    info["smooth"] = _mask(display)
                send("preview", {**info, "id": self.current, "png": _mask(image)})
            except (OSError, ValueError, KeyError, TypeError, IndexError, OverflowError) as exc:
                send(
                    "preview",
                    {
                        "id": self.current,
                        "error": str(exc),
                        "problemRow": getattr(exc, "row", None),
                        "problemObject": getattr(exc, "object_index", None),
                    },
                )
            return False

        schedule(advance)

    def export(self, request):
        """PNG output always uses 360 dpi, independent of the printer or tape color."""
        return self.export_page(request)[0]

    def export_page(self, request):
        """Return the displayed page and the exact payloads for its generated codes."""
        width = request["width"]
        series = self._select(request["doc"])
        if series:
            image, info = series.render(request.get("page", 0), width)
        else:
            image, info = compose(request["doc"], width)
        if info["error"]:
            raise ValueError(info["error"])
        if request["doc"].get("cut", {}).get("mirror"):
            image = ImageOps.mirror(image)
        return image, [b["codeValue"] for b in info["boxes"] if "codeValue" in b]


def thumbnail(request):
    """Show a small, transient copy of the saved page without touching the editor's cache."""
    image = Preview().export(request).convert("L")
    image.thumbnail((280, 88), Image.Resampling.LANCZOS)
    return png(image)
