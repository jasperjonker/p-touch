"""Expand a selected digit range and prepare a single, ordered Brother job."""

import math

from .artwork import tile_for
from .design import compose, dots, measure, resolve_links
from .tabular import validate_snapshot
from .templates import SLOTS


class BatchError(ValueError):
    """A selected page failed validation. Keep its original position available to the editor."""

    def __init__(self, series, index, cause):
        self.page = index
        self.object_index = getattr(cause, "object_index", None)
        self.row = series.values[index]
        super().__init__(f"{series.label(index)} • {cause}")


class Series:
    def __init__(self, doc):
        self.doc = doc
        self.layouts = {}
        self._tiles = {}
        self._tile_bytes = 0

    def _fixed(self, item):
        # Preview, validation and output encode the same symbol. Keep the result
        # only for this snapshot and bound the combined monochrome artwork.
        if item.get("points"):
            return tile_for(item)
        key = tuple((k, v) for k, v in item.items() if isinstance(v, (str, int, float)))
        if key in self._tiles:
            return self._tiles[key]
        tile = tile_for(item)
        cost = tile.width * tile.height
        if self._tile_bytes + cost <= 12 * 1024 * 1024 and len(self._tiles) < 2048:
            self._tile_bytes += cost
            self._tiles[key] = tile
        return tile

    def copies(self, index):
        return 1

    def measure_batch(self, width):
        """Check all selected pages before enabling print. Yield to the event loop page by page."""
        if width in self.layouts:
            return
        longest = 0
        caps = {}
        for index in range(len(self.values)):
            try:
                self.copies(index)
                layout = measure(self.at(index), width, draw_fixed=self._fixed)
                longest = max(longest, layout.length)
                for i, part in enumerate(layout.placements):
                    if part.size:
                        field = 0 if self.doc.get("template") else i
                        caps[field] = min(caps.get(field, part.size), part.size)
            except ValueError as exc:
                raise BatchError(self, index, exc) from exc
            yield True
        # Resolve every field to the most restrictive selected size before checking the
        # actual positions. A pinned object can move when all labels use a common length.
        reserve = (
            self.doc["layout"] == "row"
            and not self.doc.get("template")
            and len(self.doc["items"]) > 1
        )
        widths = [0] * len(self.doc["items"]) if reserve else None
        for index in range(len(self.values)):
            try:
                _, info = compose(
                    self._fitted(index, caps), width, batch_length=longest, draw_fixed=self._fixed
                )
                if info["error"]:
                    error = BatchError(self, index, info["error"])
                    error.object_index = info["problemObject"]
                    raise error
                if widths:
                    for i, box in enumerate(info["boxes"]):
                        widths[i] = max(widths[i], box["w"])
            except BatchError:
                raise
            except ValueError as exc:
                raise BatchError(self, index, exc) from exc
            yield True
        if widths:
            # Center each variable value in its own slot so the following objects
            # never shift between records, even when different fields are widest.
            needed = (
                sum(widths) + (len(widths) - 1) * dots(self.doc.get("gap", 1)) + 2 * info["left"]
            )
            if needed > longest:
                if not self.doc["length"] and needed <= dots(500):
                    longest = needed
                elif any(item.get("locked") for item in self.doc["items"]):
                    available = longest - (needed - sum(widths))
                    caps, widths = yield from self._fit_columns(caps, widths, available)
                else:
                    widths = None
        self.layouts[width] = longest, caps, widths

    def _fit_columns(self, caps, widths, available):
        """The largest values of separate fields can occur on different rows.
        Find the largest shared type ceiling that fits both column maxima together.
        """
        low, high = 2, max((round(s * 2) for s in caps.values()), default=0) - 1
        best = None
        problem = 0
        while low <= high:
            step = (low + high) // 2
            trial = {
                i: min(size, max(step, math.ceil(2 * self.doc["items"][i].get("minSize", 1))) / 2)
                for i, size in caps.items()
            }
            columns = [0 if i in trial else w for i, w in enumerate(widths)]
            for index in range(len(self.values)):
                items = self.at(index)["items"]
                for i, size in trial.items():
                    columns[i] = max(columns[i], tile_for(dict(items[i], size=size)).width)
                yield True
                if sum(columns) > available:
                    problem = index
                    break
            if sum(columns) <= available:
                best = trial, columns
                low = step + 1
            else:
                high = step - 1
        if not best:
            raise BatchError(
                self,
                problem,
                "Allow more length or shorten the values to keep locked columns in place.",
            )
        return best

    def _fitted(self, index, caps):
        page = self.at(index)
        for i, size in caps.items():
            page["items"][i].update(minSize=size, maxSize=size)
        return page

    def render(self, index, width, high_res=False, *, screen=False):
        for _ in self.measure_batch(width):
            pass
        length, caps, widths = self.layouts[width]
        return compose(
            self._fitted(index, caps),
            width,
            batch_length=length,
            high_res=high_res,
            screen=screen,
            row_widths=widths,
            draw_fixed=self._fixed,
        )


class Sequence(Series):
    def __init__(self, doc):
        super().__init__(doc)
        targets = [item for item in doc["items"] if item.get("numbering")]
        if len(targets) != 1:
            raise ValueError("Choose one object for auto numbering.")
        self.target = targets[0]
        if self.target["kind"] not in ("barcode", "text", "qr") or self.target.get("linked"):
            raise ValueError("Number the source text of a linked code.")
        n = self.target["numbering"]
        start, end, step = n["start"], n["end"], n["step"]
        if not (
            isinstance(start, str)
            and start.isascii()
            and start.isdigit()
            and len(start) <= 12
            and type(end) is int
            and 0 <= end < 10**12
            and type(step) is int
            and 1 <= step < 10**12
        ):
            raise ValueError("Enter whole numbers and a positive step.")
        self.before, self.after = n["before"], n["after"]
        self.padding = len(start) if start.startswith("0") else 1
        direction = 1 if int(start) <= end else -1
        self.values = range(int(start), end + direction, direction * step)
        if len(self.values) > 500:
            raise ValueError("Choose up to 500 labels per batch.")
        if self.value(0) != self.target["value"]:
            raise ValueError("Select the starting digits again.")

    def value(self, index):
        return self.before + str(self.values[index]).zfill(self.padding) + self.after

    def at(self, index):
        if type(index) is not int or not 0 <= index < len(self.values):
            raise ValueError("Choose a label in this sequence.")
        items = [dict(item) for item in self.doc["items"]]
        items[self.doc["items"].index(self.target)]["value"] = self.value(index)
        return dict(self.doc, items=list(resolve_links(items)))

    def label(self, index):
        return f"Number {self.values[index]}"

    def prepare(self, width, copies, high_res=False):
        """Prepare just this sequence using the same page writer as mixed jobs."""
        from .jobs import prepare_job

        job = prepare_job([{"doc": self.doc, "copies": copies, "width": width}], width, high_res)
        return job.stream, job.length


class Records(Series):
    """Map selected spreadsheet records to physical pages without modifying the source."""

    def __init__(self, doc):
        super().__init__(doc)
        data = doc["batch"]
        validate_snapshot(data)
        self.columns = {field["id"]: i for i, field in enumerate(data["columns"])}
        self.quantity = data.get("copiesField")
        targets = [item for item in doc["items"] if item.get("field")]
        if not targets:
            raise ValueError("Map a column to text or a code in Batch.")
        for item in targets:
            if item["field"] not in self.columns:
                raise ValueError("A mapped column is missing. Review the fields in Batch.")
            if (
                item["kind"] not in ("text", "qr", "barcode")
                or item.get("linked")
                or item.get("numbering")
            ):
                raise ValueError("Map only independent text and codes to a column.")
        selected = [(i, row["cells"]) for i, row in enumerate(data["rows"], 1) if row["selected"]]
        if not selected:
            raise ValueError("Select at least one row in Batch.")
        self.slots = 1
        template = doc.get("template") or {}
        if template.get("kind") in SLOTS:
            self.slots = template["count"]
            if type(self.slots) is not int or not 1 <= self.slots <= 96:
                raise ValueError("Choose 1–96 positions per strip.")
        self.pages = [selected[i : i + self.slots] for i in range(0, len(selected), self.slots)]
        self.values = [group[0][0] for group in self.pages]
        if len(self.pages) > 500:
            raise ValueError("Choose up to 500 labels including copies.")
        self.sequence = Sequence(doc) if any(i.get("numbering") for i in doc["items"]) else None
        if self.sequence and len(self.sequence.values) < len(self.pages):
            raise ValueError("Extend the numbering range to cover every selected label.")

    def label(self, index):
        group = self.pages[index]
        if len(group) > 1:
            return f"Rows {group[0][0]}–{group[-1][0]}"
        return f"Row {group[0][0]}"

    def value(self, index):
        return self.label(index)

    def copies(self, index):
        if not self.quantity:
            return 1
        values = {cells[self.columns[self.quantity]].strip() for _, cells in self.pages[index]}
        if len(values) > 1:
            raise ValueError("Every position on the same strip needs the same copy count.")
        value = values.pop()
        if (
            not value.isascii()
            or not value.isdigit()
            or len(value) > 4
            or not 1 <= int(value) <= 20
        ):
            raise ValueError("Choose 1–20 copies.")
        return int(value)

    def at(self, index):
        if type(index) is not int or not 0 <= index < len(self.pages):
            raise ValueError("Choose a selected row in Batch.")
        page = self.sequence.at(index) if self.sequence else dict(self.doc)
        items = [dict(i) for i in page["items"]]
        slots = (page.get("template") or {}).get("kind") in SLOTS
        if slots:
            page["template"] = dict(page["template"], literal=True)
        for item in items:
            if field := item.get("field"):
                cells = [row[self.columns[field]] for _, row in self.pages[index]]
                if slots and any("\n" in cell or "\r" in cell for cell in cells):
                    raise ValueError("Use one line of text per slot.")
                item["value"] = "\n".join(cells)
        page["items"] = list(resolve_links(items))
        return page
