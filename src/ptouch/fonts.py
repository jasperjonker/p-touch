"""Locate the same type families in source, wheel and desktop builds."""

from functools import lru_cache
from pathlib import Path
from threading import local

from PIL import ImageFont


class MissingFont(ValueError):
    """A requested face is missing, rather than merely too large to fit."""


@lru_cache(maxsize=12)
def font_path(family: str, bold: bool, italic: bool) -> str:
    """Resolve exact Liberation faces. Fontconfig may silently substitute another family."""
    if family not in ("Sans", "Serif", "Mono"):
        raise ValueError("Choose Sans, Serif or Mono.")
    name = f"Liberation {family}"
    style = ("Bold" if bold else "") + ("Italic" if italic else "") or "Regular"
    filename = f"Liberation{family}-{style}.ttf"
    path = Path(__file__).with_name("fonts") / filename
    try:
        font = ImageFont.truetype(str(path), 12)
        if font.layout_engine != ImageFont.Layout.RAQM:
            raise MissingFont(
                "This installation lacks RAQM text layout. Reinstall the bundled runtime "
                "to preserve the label dimensions. On Linux, source installations need "
                "the fribidi or libfribidi0 package."
            )
        actual_family, actual_style = font.getname()
        if actual_family == name and actual_style.replace(" ", "") == style:
            return str(path)
    except OSError:
        pass
    raise MissingFont(f"Missing bundled font {name} {style}. Reinstall P-touch Labels.")


_faces = local()


def _face(path, size):
    # FreeType faces have mutable state. Each preview/export worker owns its own cache.
    if not hasattr(_faces, "get"):
        _faces.get = lru_cache(maxsize=48)(ImageFont.truetype)
    return _faces.get(path, size)


@lru_cache(maxsize=4096)
def _missing(path, char):
    # Test the actual bundled face against its .notdef glyph at a fixed size.
    # An unassigned Unicode noncharacter always uses the font's missing-glyph shape.
    face = _face(path, 48)
    missing = face.getmask("\U0010ffff")
    glyph = face.getmask(char)
    return glyph.size == missing.size and bytes(glyph) == bytes(missing)


def check_characters(font, text):
    if text.isascii() and text.replace("\n", "").isprintable():
        return
    for char in dict.fromkeys(text):
        if char == "\n" or " " <= char <= "~":
            continue
        if _missing(font.path, char):
            raise MissingFont(
                f"{font.getname()[0]} cannot print U+{ord(char):04X} ({char!r}). Replace this character or use an image."
            )


def font_for(item, scale):
    path = font_path(item.get("font", "Sans"), bool(item.get("bold")), bool(item.get("italic")))
    # Five printer dots per point at 360 dpi. Keep old point sizes stable.
    size = max(5, min(600, round(item["size"] * 5)) * scale)
    return _face(path, size)
