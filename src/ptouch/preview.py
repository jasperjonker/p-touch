"""Render editor previews incrementally and ignore obsolete requests."""

from PIL import Image, ImageOps

from .design import compose, png
from .jobs import numbered
from .media import supports_high_res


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
        high_res = bool(request.get("quality") and supports_high_res(request.get("device")))
        steps = series.measure_batch(width) if series else iter(())

        def advance():
            if request["id"] != self.current:
                return False
            try:
                if next(steps, False):
                    return True
                if series:
                    image, info = series.render(request.get("page", 0), width, high_res)
                else:
                    image, info = compose(request["doc"], width, high_res=high_res)
                mask = Image.new("RGBA", image.size, (0, 0, 0, 0))
                mask.putalpha(ImageOps.invert(image.convert("L")))
                send("preview", {**info, "id": self.current, "png": png(mask)})
            except (OSError, ValueError, KeyError, TypeError, IndexError, OverflowError) as exc:
                send("preview", {"id": self.current, "error": str(exc)})
            return False

        schedule(advance)

    def export(self, request):
        """PNG output always uses 360 dpi, independent of the printer or tape color."""
        width = request["width"]
        series = self._select(request["doc"])
        if series:
            image, info = series.render(request.get("page", 0), width)
        else:
            image, info = compose(request["doc"], width)
        if info["error"]:
            raise ValueError(info["error"])
        return image
