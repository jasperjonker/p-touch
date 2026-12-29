"""Locate the same type families on all supported Linux distributions."""

import subprocess
from functools import lru_cache

from PIL import ImageFont


class MissingFont(ValueError):
    """A requested face is missing, rather than merely too large to fit."""


@lru_cache(maxsize=12)
def font_path(family: str, bold: bool, italic: bool) -> str:
    """Resolve exact Liberation faces. Fontconfig may silently substitute another family."""
    if family not in ("Sans", "Serif", "Mono"):
        raise ValueError("Choose Sans, Serif or Mono.")
    name = f"Liberation {family}"
    weight = "bold" if bold else "regular"
    slant = "italic" if italic else "roman"
    style = ("Bold" if bold else "") + ("Italic" if italic else "") or "Regular"
    filename = f"Liberation{family}-{style}.ttf"
    try:
        path = subprocess.check_output(
            ["fc-match", "-f", "%{file}", f"{name}:weight={weight}:slant={slant}"],
            text=True,
            timeout=3,
        )
    except (OSError, subprocess.SubprocessError):
        path = None
    # Pillow can also resolve the filename in XDG font directories.
    for candidate in (path, filename):
        if not candidate:
            continue
        try:
            font = ImageFont.truetype(candidate, 12)
        except OSError:
            continue
        actual_family, actual_style = font.getname()
        if actual_family == name and actual_style.replace(" ", "") == style:
            return font.path
    raise MissingFont(f"Install the Liberation fonts for {name} {style} and restart P-touch.")


def font_for(item, scale):
    path = font_path(item.get("font", "Sans"), bool(item.get("bold")), bool(item.get("italic")))
    # Five printer dots per point at 360 dpi. Keep old point sizes stable.
    size = max(5, min(600, round(item["size"] * 5)) * scale)
    return ImageFont.truetype(path, size)
