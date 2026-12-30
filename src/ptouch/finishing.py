"""Turn copy counts into explicitly bounded backing strips before rasterization."""

from dataclasses import dataclass
from itertools import groupby

from .media import PROFILE


@dataclass(frozen=True)
class Finish:
    cut: str = "full"
    mirror: bool = False

    @property
    def flags(self):
        # ESC i M (auto / mirror), ESC i A (cut every n), ESC i K (expanded mode).
        # Explicit page breaks keep irregular copy groups and the last partial strip separate.
        automatic = self.cut in ("full", "chain")
        mode = (0x40 if automatic else 0) | (0x80 if self.mirror else 0)
        expanded = {"full": 8, "half": 12, "chain": 0, "manual": 24}[self.cut]
        return mode, int(automatic), expanded


def check_material(doc, media):
    if not media:
        return
    material = doc.get("material", "auto")
    if material == "flexible" and media != "Flexible ID":
        raise ValueError(
            "This design needs Flexible ID tape. Change the cassette or the material setting."
        )
    if material == "standard" and media not in ("Laminated", "Non-laminated"):
        raise ValueError("This design needs standard TZe tape. Review the material setting.")
    if media not in ("Laminated", "Non-laminated", "Flexible ID"):
        raise ValueError("Use standard TZe or Flexible ID tape.")


def check_cut(mode, media):
    if mode in ("half", "pair", "group") and media and media not in PROFILE.half_cut:
        raise ValueError("Half cuts need laminated TZe or Flexible ID tape. Choose full cuts.")


def finishes(settings, quantities, *, media=None, final=True, test=False):
    mode = "full" if test else settings.get("mode", "full")
    mirror = settings.get("mirror", False)
    interval = settings.get("interval", 2)
    if mode not in ("full", "half", "pair", "group", "chain", "manual"):
        raise ValueError("Choose a supported cutting mode.")
    if mode == "group" and (type(interval) is not int or not 1 <= interval <= 255):
        raise ValueError("Group 1–255 labels per backing strip.")
    check_cut(mode, media)
    if mode == "chain" and not final:
        raise ValueError("Only the last queued design can leave tape in the printer.")
    total = sum(quantities)
    number = 0
    result = []
    for copies in quantities:
        for index in range(copies):
            number += 1
            match mode:
                case "chain":
                    cut = "chain" if number == total else "full"
                case "manual":
                    cut = "manual"
                case "pair":
                    cut = "full" if index + 1 == copies else "half"
                case "group":
                    cut = "full" if number % interval == 0 or number == total else "half"
                case "half":
                    cut = "full" if number == total else "half"
                case _:
                    cut = "full"
            result.append(Finish(cut, mirror))
    return result


def describe(finishing):
    full = sum(f.cut == "full" for f in finishing)
    half = sum(f.cut == "half" for f in finishing)
    manual = sum(f.cut == "manual" for f in finishing)
    notes = []
    if full:
        notes.append(f"{full} full cut{'s' if full != 1 else ''}")
    if half:
        notes.append(f"{half} half cut{'s' if half != 1 else ''}")
    if manual:
        notes.append(f"{manual} to finish by hand")
    if finishing[-1].cut == "chain":
        notes.append("Tape stays inside. Press Feed/Cut on the printer when finished.")
    if any(f.mirror for f in finishing):
        notes.append("Mirrored output")
    return " · ".join(notes)


BOUNDARIES = {
    "full": "Full cut",
    "half": "Half cut",
    "manual": "Hand finish",
    "chain": "Hold in printer",
}


def cut_order(finishing):
    steps = []
    for key, group in groupby(finishing, key=lambda f: f.cut):
        count = len(list(group))
        steps.append(BOUNDARIES[key] + (f" × {count}" if count > 1 else ""))
    return " → ".join(steps)
