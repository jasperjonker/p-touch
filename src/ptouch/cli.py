"""PT-P950NW label editor and command-line tools."""
import argparse
from importlib.metadata import version
import subprocess

from PIL import Image, ImageDraw, ImageFont

from .printer import DPM, FEED, TAPE, detect, status, submit

FONT = "/usr/share/fonts/google-noto-vf/NotoSans[wght].ttf"


def render(text, width, length=0):
    paper, printable, _ = TAPE[width]
    text = text.strip()
    if not text or len(text) > 250 or len(text.splitlines()) > 2:
        raise ValueError("Enter one or two lines, up to 250 characters.")
    if length and not 10 <= length <= 500:
        raise ValueError("Choose a length between 10 and 500 mm, or 0 for automatic.")
    draw = ImageDraw.Draw(Image.new("L", (1, 1)))
    max_height = round(printable * .80)
    limit = round((length or 500) * DPM) - 2 * FEED - 12
    best = None
    lo, hi = 8, 2 * printable
    while lo <= hi:
        size = (lo + hi) // 2
        font = ImageFont.truetype(FONT, size)
        font.set_variation_by_axes([700])
        style = dict(font=font, spacing=round(size * .08), align="center")
        x, y, r, b = draw.multiline_textbbox((0, 0), text, **style)
        if r-x <= limit and b-y <= max_height:
            best = style, x, y, r-x, b-y
            lo = size + 1
        else:
            hi = size - 1
    if best is None:
        raise ValueError("Use shorter text or a longer label.")
    style, x, y, w, h = best
    n = round(length * DPM) if length else max(170, round(w) + 2 * FEED + 28)
    image = Image.new("L", (n, paper), 255)
    ImageDraw.Draw(image).multiline_text(((n-w)//2-x, (paper-h)//2-y), text, fill=0, **style)
    return image.convert("1", dither=Image.Dither.NONE)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version", action="version", version=f"p-touch {version('p-touch')}")
    p.add_argument("text", nargs="?", default="")
    p.add_argument("--width", type=int, choices=TAPE, help="TZe width in mm (4 for 3.5 mm)")
    p.add_argument("--length", type=int, default=0, help="Label length in mm (0 = auto)")
    p.add_argument("--copies", type=int, default=1)
    action = p.add_mutually_exclusive_group()
    action.add_argument("--status", action="store_true")
    action.add_argument("--detect", action="store_true")
    action.add_argument("--preview", metavar="IMAGE.png")
    action.add_argument("--print", dest="send", action="store_true")
    action.add_argument("--test", action="store_true", help="Print one compact BBX-1 test on standard TZe tape")
    args = p.parse_args(argv)
    try:
        if args.status:
            print(status())
        elif args.test:
            print(submit(render("BBX-1", 4, 20), 4, check_width=False))
        elif args.detect:
            width = detect()
            print(f"{3.5 if width == 4 else width} mm")
        elif args.send or args.preview:
            width = args.width or detect()
            im = render(args.text, width, args.length)
            if args.send:
                print(submit(im, width, args.copies))
            else:
                im.save(args.preview)
        else:
            try:
                from .studio import editor
            except (ImportError, ValueError) as exc:
                p.error(f"GTK 4 and WebKitGTK 6 are required for the editor. {exc}")
            editor(args.text, args.width, args.length, args.copies)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        p.error(str(exc))
