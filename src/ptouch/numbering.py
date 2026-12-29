"""Expand a selected digit range and prepare a single, ordered Brother job."""

from .design import compose, measure, resolve_links


class Sequence:
    def __init__(self, doc):
        self.doc = doc
        self.lengths = {}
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

    def measure_batch(self, width):
        """Yield after each page so the editor can process input during a long scan."""
        if self.doc["length"] or width in self.lengths:
            return
        longest = 0
        for i, number in enumerate(self.values):
            try:
                longest = max(longest, measure(self.at(i), width).length)
            except ValueError as exc:
                raise ValueError(f"Number {number} • {exc}") from exc
            yield True
        self.lengths[width] = longest

    def render(self, index, width, high_res=False):
        for _ in self.measure_batch(width):
            pass
        return compose(
            self.at(index), width, batch_length=self.lengths.get(width), high_res=high_res
        )

    def prepare(self, width, copies, high_res=False):
        """Prepare just this sequence using the same page writer as mixed jobs."""
        from .jobs import prepare_job

        job = prepare_job([{"doc": self.doc, "copies": copies, "width": width}], width, high_res)
        return job.stream, job.length
