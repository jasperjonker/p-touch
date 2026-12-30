"""Open the P-touch label editor or print a simple label on a Brother PT-P950NW."""

import argparse
import subprocess
import sys
from functools import partial
from importlib.metadata import version
from pathlib import Path

from . import network
from .design import compose
from .media import TAPE, supports_high_res
from .printer import detect, spool, status, submit
from .project import load_project, save_png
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
    if device and not args.host and device.get("unit"):
        send = partial(spool, serial=device["unit"], queue=device["queue"])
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
    p.add_argument(
        "--open",
        type=Path,
        dest="project",
        metavar="DESIGN.ptouch",
        help="Open an editable project or export it offline",
    )
    p.add_argument(
        "--page",
        type=int,
        metavar="N",
        help="Select a layout for --open and --preview (starts at 1)",
    )
    connection = p.add_mutually_exclusive_group()
    connection.add_argument("--host", help="Use the network printer’s IPv4 address or hostname")
    connection.add_argument(
        "--offline", action="store_true", help="Start the editor without querying a printer"
    )
    connection.add_argument("--usb", action="store_true", help="Use USB for this launch")
    p.add_argument("--width", type=int, choices=TAPE, help="TZe width in mm (4 for 3.5 mm)")
    p.add_argument("--length", type=int, default=0, help="Label length in mm (0 = auto)")
    p.add_argument("--copies", type=int, default=1, help="Copies per label (1–20)")
    p.add_argument(
        "--standard",
        action="store_true",
        help="Use 360 dpi with --print even when high resolution is available",
    )
    action = p.add_mutually_exclusive_group()
    action.add_argument(
        "--proof",
        type=Path,
        metavar="LABELS.html",
        help="Save a complete offline proof of the project passed to --open",
    )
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
    if args.proof and not args.project:
        p.error("Use --proof with --open DESIGN.ptouch.")
    if args.page is not None and (not args.project or not args.preview or args.page < 1):
        p.error("Use --page with --open and --preview. Pages start at 1.")
    if args.offline and (
        args.send
        or args.test
        or args.status
        or args.detect
        or (args.preview and not (args.project or args.width))
    ):
        p.error(
            "Offline mode needs a project or explicit width for previews, and cannot use a printer."
        )
    if args.project and (
        args.text
        or args.send
        or args.test
        or args.status
        or args.detect
        or args.width
        or args.length
        or args.copies != 1
    ):
        p.error("Projects supply their own layout and cannot be printed from the command line.")
    try:
        project = None
        if args.project:
            if args.project.suffix.casefold() != ".ptouch":
                raise ValueError(
                    "Use --open with a .ptouch file. Import Brother labels in Library."
                )
            project = load_project(args.project)
            if args.proof:
                from .proof import save_proof

                save_proof(args.proof, project)
                return
            if args.preview:
                from .preview import Preview

                page = args.page - 1 if args.page else project.get("page", 0)
                if page and not (
                    project.get("batch") or any(i.get("numbering") for i in project["items"])
                ):
                    raise ValueError("This project has one label.")
                image = Preview().export(
                    {"doc": project, "width": project["tapeWidth"], "page": page}
                )
                save_png(args.preview, image)
                return
        if args.offline or args.usb or (args.preview and args.width):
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
            save_png(args.preview, image)
        else:
            try:
                from .studio import editor
            except (ImportError, ValueError) as exc:
                p.error(f"Qt WebEngine is required for the editor. {exc}")
            return editor(
                args.text.strip(),
                args.width,
                args.length,
                args.copies,
                host=args.host,
                project=project,
                offline=args.offline,
            )
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        p.error(str(exc))
