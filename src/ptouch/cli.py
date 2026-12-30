"""Open the P-touch label editor or print a simple label on a Brother PT-P950NW."""

import argparse
import subprocess
import sys
from functools import partial
from importlib.metadata import version

from . import network
from .design import compose
from .media import TAPE, supports_high_res
from .printer import detect, status, submit
from .templates import simple_document


def render(text, width, length=0, *, high_res=False):
    """Render one or two lines using the editor's automatic text sizing."""
    text = text.strip()
    if not text or len(text) > 250 or len(text.splitlines()) > 2:
        raise ValueError("Enter one or two lines, up to 250 characters.")
    if length and not 10 <= length <= 500:
        raise ValueError("Choose a length between 10 and 500 mm, or 0 for automatic.")
    image, info = compose(simple_document(text, length), width, high_res=high_res)
    if info["error"]:
        raise ValueError(info["error"])
    return image


def _print_label(args, read_status):
    # USB diagnostics can run without a status query. Always check a network
    # destination before sending any job, including a diagnostic.
    device = None if args.test and not args.host else read_status()
    if device and device["error"]:
        raise ValueError(device["error"])
    send = partial(network.spool, device["address"]) if args.host else None
    if args.test:
        print(submit(render("BBX-1", 4, 20), 4, check_width=False, send=send))
        return
    width = device["width"]
    if width not in TAPE:
        raise ValueError("Load standard TZe tape.")
    if args.width and args.width != width:
        raise ValueError("The installed tape does not match --width. Check the cassette.")
    high_res = not args.standard and supports_high_res(device)
    image = render(args.text, width, args.length, high_res=high_res)
    print(
        "High resolution (360 × 720 dpi)" if high_res else "Standard (360 × 360 dpi)",
        file=sys.stderr,
    )
    print(submit(image, width, args.copies, high_res=high_res, send=send))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version", action="version", version=f"p-touch {version('p-touch')}")
    p.add_argument("text", nargs="?", default="", help="One or two lines of label text")
    connection = p.add_mutually_exclusive_group()
    connection.add_argument("--host", help="Use Wi-Fi with the printer’s IPv4 address or hostname")
    connection.add_argument("--usb", action="store_true", help="Use USB and CUPS for this launch")
    p.add_argument("--width", type=int, choices=TAPE, help="TZe width in mm (4 for 3.5 mm)")
    p.add_argument("--length", type=int, default=0, help="Label length in mm (0 = auto)")
    p.add_argument("--copies", type=int, default=1, help="Copies per label (1–20)")
    p.add_argument(
        "--standard",
        action="store_true",
        help="Use 360 dpi with --print even when high resolution is available",
    )
    action = p.add_mutually_exclusive_group()
    action.add_argument("--status", action="store_true", help="Show printer and cassette status")
    action.add_argument("--detect", action="store_true", help="Show the installed tape width")
    action.add_argument(
        "--preview", metavar="IMAGE.png", help="Save a 360 dpi PNG. Supply --width to work offline."
    )
    action.add_argument(
        "--print",
        dest="send",
        action="store_true",
        help="Print immediately at the best supported resolution",
    )
    action.add_argument(
        "--test", action="store_true", help="Print one compact BBX-1 test on standard TZe tape"
    )
    args = p.parse_args(argv)
    if args.standard and not args.send:
        p.error("Use --standard with --print.")
    try:
        if args.usb or (args.preview and args.width):
            # Explicit-width previews never read local connection settings.
            args.host = ""
        elif args.host is not None:
            args.host = network.validate_host(args.host)
        else:
            args.host = network.default_host()
        read_status = partial(network.status, args.host) if args.host else status
        if args.status:
            print(read_status())
        elif args.detect:
            width = detect(read_status)
            print(f"{3.5 if width == 4 else width} mm")
        elif args.send or args.test:
            _print_label(args, read_status)
        elif args.preview:
            image = render(args.text, args.width or detect(read_status), args.length)
            image.save(args.preview, format="PNG", dpi=(360, 360))
        else:
            try:
                from .studio import editor
            except (ImportError, ValueError) as exc:
                p.error(f"GTK 4 and WebKitGTK 6 are required for the editor. {exc}")
            return editor(args.text.strip(), args.width, args.length, args.copies, host=args.host)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        p.error(str(exc))
