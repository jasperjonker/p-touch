"""Freeze all rows, quantities, artwork and finishing before touching the printer."""

from dataclasses import dataclass
from tempfile import TemporaryFile
from typing import BinaryIO

from .design import compose
from .finishing import Finish, check_material, describe, finishes
from .media import DPM, PROFILE, TAPE
from .numbering import BatchError, Records, Sequence, Series
from .raster import raster, read_page

MAX_LABELS = 500


@dataclass(frozen=True)
class ReviewPage:
    name: str
    first: int
    copies: int
    length: int
    page_end: int
    codes: tuple[str, ...]


@dataclass
class PreparedJob:
    stream: BinaryIO
    width: int
    count: int
    length: int
    high_res: bool
    summary: str
    finishing: list[Finish]
    review: list[ReviewPage]
    feed_note: str = ""

    def artwork(self, index):
        page = self.review[index]
        return read_page(
            self.stream,
            page.page_end,
            self.width,
            page.length,
            high_res=self.high_res,
            mirror=self.finishing[page.first].mirror,
        )

    @property
    def advanced(self):
        return any(f != Finish() for f in self.finishing)

    def details(self, device):
        width = 3.5 if self.width == 4 else self.width
        quality = "High resolution · 360 × 720 dpi" if self.high_res else "Standard · 360 × 360 dpi"
        cuts = describe(self.finishing)
        if not self.advanced:
            cuts = "Auto cut · " + cuts
        else:
            cuts += "\nCheck the first print. Advanced finishing is unverified on hardware."
        if self.feed_note:
            cuts += "\n" + self.feed_note
        return (
            f"{self.summary}\n{quality}\n"
            f"{self.length / DPM:.1f} mm of labels · ~{self.length / DPM + PROFILE.initial_feed_mm:.0f} mm "
            f"including a {PROFILE.initial_feed_mm} mm initial feed allowance\n"
            f"{width} mm · {device['ink']} on {device['tape'].lower()} · {device['media']}\n{cuts}"
        )


def numbered(doc):
    if doc.get("batch"):
        return Records(doc)
    if any(item.get("field") for item in doc["items"]):
        raise ValueError("This template needs data. Map the fields in Batch.")
    if any(item.get("numbering") for item in doc["items"]):
        return Sequence(doc)
    return None


@dataclass
class Part:
    doc: dict
    series: Series | None
    pages: list[int]
    quantities: list[int]
    finishing: list[Finish]
    action: str

    @property
    def count(self):
        return sum(self.quantities)


def plan_part(entry, width, *, media=None, final=True):
    if width not in TAPE:
        raise ValueError("Choose a supported tape width.")
    doc = entry["doc"]
    if entry["width"] != width or doc.get("tapeWidth", width) != width:
        raise ValueError(
            "This design does not match the loaded tape. Use the same width for the whole job."
        )
    if doc.get("review") and not doc["review"].get("accepted"):
        raise ValueError("Review the Brother import and resolve missing content before printing.")
    check_material(doc, media)
    copies = entry["copies"]
    if type(copies) is not int or not 1 <= copies <= 20:
        raise ValueError("Choose 1–20 copies.")
    series = numbered(doc)
    count = len(series.values) if series else 1
    quantities = []
    for index in range(count):
        try:
            amount = copies * (series.copies(index) if series else 1)
            if amount > 20:
                raise ValueError("Choose 1–20 copies per label including the quantity column.")
        except ValueError as exc:
            raise BatchError(series, index, exc) from exc
        quantities.append(amount)
    if sum(quantities) > MAX_LABELS:
        raise ValueError(f"Choose up to {MAX_LABELS} labels including copies.")
    action = entry.get("action", "all")
    if action not in ("all", "test", "reprint"):
        raise ValueError("Choose a print action.")
    pages = list(range(count))
    if action != "all":
        page = entry.get("page", 0)
        if type(page) is not int or page not in pages:
            raise ValueError("Select a label in this batch.")
        pages = [page]
        quantities = [1 if action == "test" else quantities[page]]
    cuts = finishes(doc.get("cut", {}), quantities, media=media, final=final, test=action == "test")
    return Part(doc, series, pages, quantities, cuts, action)


def _summary(parts):
    if len(parts) > 1:
        return f"{len(parts)} queued designs in one print job"
    part = parts[0]
    series = part.series
    if part.action != "all":
        label = series.value(part.pages[0]) if series else part.doc.get("name", "")
        return ("Test label" if part.action == "test" else "Reprint") + (
            f" · {label}" if label else ""
        )
    if series:
        first, last = (series.value(i).replace("\n", " ") for i in (0, -1))
        if isinstance(series, Records):
            return f"{first} → {last}\n{len(part.pages)} selected layouts · {part.count} labels"
        return f"{first} → {last}\n{len(part.pages)} numbers × {part.quantities[0]} each"
    return part.doc.get("name") or "Current label"


def plan_job(entries, width, *, media=None):
    """Apply the same limits and cut boundaries to the queue proof and print job."""
    if not entries:
        raise ValueError("Add a label to the queue first.")
    parts, total = [], 0
    for index, entry in enumerate(entries, 1):
        try:
            part = plan_part(entry, width, media=media, final=index == len(entries))
        except ValueError as exc:
            if len(entries) > 1:
                raise ValueError(f"Label group {index} • {exc}") from exc
            raise
        total += part.count
        if total > MAX_LABELS:
            raise ValueError(f"Choose up to {MAX_LABELS} labels including copies.")
        parts.append(part)
    return parts, total


def prepare_job(entries, width, high_res=False, *, media=None):
    """Validate every row, keeping each range's common length and copy order."""
    parts, total = plan_job(entries, width, media=media)
    data = TemporaryFile()  # noqa: SIM115 -- the caller owns the stream until confirmation
    page = length = 0
    feed_note = ""
    finishing = [finish for part in parts for finish in part.finishing]
    review = []
    try:
        for group, part in enumerate(parts, 1):
            for index, copies in zip(part.pages, part.quantities, strict=True):
                try:
                    if part.series:
                        image, info = part.series.render(index, width, high_res)
                    else:
                        image, info = compose(part.doc, width, high_res=high_res)
                    if info["error"]:
                        raise ValueError(info["error"])
                except ValueError as exc:
                    prefix = f"Label group {group} • " if len(parts) > 1 else ""
                    if part.series and not isinstance(exc, BatchError):
                        prefix += f"{part.series.label(index)} • "
                    raise ValueError(prefix + str(exc)) from exc
                feed_note = feed_note or PROFILE.feed_note(info["w"])
                length += info["w"] * copies
                for copy_index in range(copies):
                    data.write(
                        raster(
                            image,
                            width,
                            first=page == 0,
                            last=page == total - 1,
                            high_res=high_res,
                            finish=finishing[page],
                        )
                    )
                    if copy_index == 0:
                        title = part.doc.get("name") or f"Design {group}"
                        if part.series:
                            title += " · " + part.series.label(index)
                        codes = tuple(b["codeValue"] for b in info["boxes"] if "codeValue" in b)
                        review.append(
                            ReviewPage(title, page, copies, info["w"], data.tell(), codes)
                        )
                    page += 1
        data.seek(0)
        return PreparedJob(
            data, width, total, length, high_res, _summary(parts), finishing, review, feed_note
        )
    except BaseException:
        data.close()
        raise


def submit_confirmed(job, expected, read_status, send):
    """Recheck the actual device after confirmation and before handing off any bytes."""
    live = read_status()
    if live != expected or live["error"] or live["width"] != job.width:
        raise ValueError("Printer status changed. Refresh and review the preview before printing.")
    return send(stdin=job.stream)
