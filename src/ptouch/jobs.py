"""Prepare a complete job before any printer I/O. One physical label per page."""

from dataclasses import dataclass
from tempfile import TemporaryFile
from typing import BinaryIO

from .design import compose
from .media import DPM, TAPE
from .numbering import Sequence
from .raster import raster

MAX_LABELS = 500


@dataclass
class PreparedJob:
    stream: BinaryIO
    width: int
    count: int
    length: int
    high_res: bool
    summary: str

    def details(self, device):
        width = 3.5 if self.width == 4 else self.width
        quality = "High resolution · 360 × 720 dpi" if self.high_res else "Standard · 360 × 360 dpi"
        return (
            f"{self.summary}\n{quality}\n"
            f"{self.length / DPM:.1f} mm of labels, excluding initial feed\n"
            f"{width} mm · {device['ink']} on {device['tape'].lower()} · Auto cut"
        )


def numbered(doc):
    if any(item.get("numbering") for item in doc["items"]):
        return Sequence(doc)
    return None


def _plan(entries, width):
    if not entries:
        raise ValueError("Add a label to the queue first.")
    if width not in TAPE:
        raise ValueError("Choose a supported tape width.")
    parts = []
    total = 0
    for index, entry in enumerate(entries, 1):
        if entry["width"] != width:
            raise ValueError(
                f"Label group {index} does not match the loaded tape. Use the same width for the whole job."
            )
        copies = entry["copies"]
        if type(copies) is not int or not 1 <= copies <= 20:
            raise ValueError("Choose 1–20 copies.")
        doc = entry["doc"]
        series = numbered(doc)
        count = len(series.values) if series else 1
        total += count * copies
        if total > MAX_LABELS:
            raise ValueError(f"Choose up to {MAX_LABELS} labels including copies.")
        parts.append((doc, series, count, copies))
    return parts, total


def _summary(parts):
    if len(parts) > 1:
        return f"{len(parts)} queued designs in one print job"
    doc, series, count, copies = parts[0]
    if series:
        first, last = (series.value(i).replace("\n", " ") for i in (0, -1))
        return f"{first} → {last}\n{count} numbers × {copies} each"
    return doc.get("name") or "Current label"


def prepare_job(entries, width, high_res=False):
    """Validate all entries, keeping each range's common length and copy order."""
    parts, total = _plan(entries, width)
    data = TemporaryFile()  # noqa: SIM115 -- the caller owns the stream until confirmation
    page = length = 0
    try:
        for group, (doc, series, count, copies) in enumerate(parts, 1):
            for index in range(count):
                try:
                    if series:
                        image, info = series.render(index, width, high_res)
                    else:
                        image, info = compose(doc, width, high_res=high_res)
                    if info["error"]:
                        raise ValueError(info["error"])
                except ValueError as exc:
                    prefix = f"Label group {group} • " if len(parts) > 1 else ""
                    if series:
                        prefix += f"Number {series.values[index]} • "
                    raise ValueError(prefix + str(exc)) from exc
                length += info["w"] * copies
                for _ in range(copies):
                    data.write(
                        raster(
                            image, width, first=page == 0, last=page == total - 1, high_res=high_res
                        )
                    )
                    page += 1
        data.seek(0)
        return PreparedJob(data, width, total, length, high_res, _summary(parts))
    except BaseException:
        data.close()
        raise


def submit_confirmed(job, expected, read_status, send):
    """Recheck the actual device after confirmation and before handing bytes to CUPS."""
    live = read_status()
    if live != expected or live["error"] or live["width"] != job.width:
        raise ValueError("Printer status changed. Refresh and review the preview before printing.")
    return send(stdin=job.stream)
