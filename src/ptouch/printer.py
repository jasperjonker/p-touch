"""Brother PT-P950NW, raster command reference v1.02, pp. 20, 24–30, 33–40."""

import os
import select
import subprocess
import time
from pathlib import Path

from .media import DPM, FEED, TAPE, supports_high_res
from .raster import raster

# Keep the original printer imports available to existing scripts.
__all__ = [
    "DPM",
    "FEED",
    "TAPE",
    "SubmissionUncertain",
    "decode",
    "detect",
    "raster",
    "spool",
    "status",
    "submit",
    "supports_high_res",
    "usb_device",
]

QUEUE = os.environ.get("PTOUCH_QUEUE", "PT-P950NW")
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "ptouch-labels"
SERIAL_FILE = CONFIG / "printer-serial.txt"
COLORS = {
    1: ("White", "#ffffff"),
    2: ("Other", None),
    3: ("Clear", "#e2e7ea"),
    4: ("Red", "#d52227"),
    5: ("Blue", "#1454b6"),
    6: ("Yellow", "#ffdf30"),
    7: ("Green", "#1d9b62"),
    8: ("Black", "#121315"),
    9: ("Clear", "#65717b"),
    10: ("Gold", "#c7a650"),
    32: ("Matte white", "#fafafa"),
    33: ("Matte clear", "#e1e7eb"),
    34: ("Matte silver", "#b6babe"),
    35: ("Satin gold", "#cfb671"),
    36: ("Satin silver", "#c9cbcf"),
    48: ("Dark blue", "#11397b"),
    49: ("Dark red", "#ad1525"),
    64: ("Fluorescent orange", "#ff7435"),
    65: ("Fluorescent yellow", "#edff26"),
    80: ("Berry pink", "#f39fc0"),
    81: ("Light gray", "#cacaca"),
    82: ("Lime green", "#c3ed61"),
    96: ("Yellow", "#fdde52"),
    97: ("Pink", "#ee9bb5"),
    98: ("Blue", "#3280c7"),
    112: ("White", "#fff"),
    144: ("White", "#fff"),
    145: ("Yellow", "#ffdf30"),
    240: ("Cleaning", None),
    241: ("Stencil", None),
    255: ("Incompatible", None),
}
MEDIA = {
    0: "No tape",
    1: "Laminated",
    3: "Non-laminated",
    4: "Fabric",
    17: "Heat shrink 2:1",
    19: "FLe",
    20: "Flexible ID",
    21: "Satin",
    23: "Heat shrink 3:1",
    255: "Incompatible",
}
ERRORS = [
    "No cassette",
    "Tape empty",
    "Cutter jam",
    "Weak battery",
    "In use",
    "Error 1.5",
    "Check adapter voltage",
    "Error 1.7",
    "Wrong tape",
    "Buffer full",
    "Communication error",
    "Communication buffer full",
    "Cover open",
    "Overheating",
    "Mark not detected",
    "System error",
]


def decode(pkt):
    if len(pkt) != 32 or not pkt.startswith(b"\x80\x20B0p"):
        raise ValueError("Unexpected printer status.")
    errors = [m for i, m in enumerate(ERRORS) if (pkt[8] | pkt[9] << 8) & (1 << i)]
    if pkt[7]:
        errors.append(f"Extended error {pkt[7]:02X}")
    if pkt[19] == 1:
        errors.append("Printing")
    if pkt[11] not in (1, 3, 20) or pkt[10] not in TAPE or max(pkt[24:26]) >= 240:
        errors.append("Load standard TZe tape")
    ink, fg = COLORS.get(pkt[25], ("Unknown", None))
    tape, bg = COLORS.get(pkt[24], ("Unknown", None))
    if not fg or not bg or fg == bg:
        fg, bg = "#111111", "#ffffff"
    return {
        "width": pkt[10],
        "media": MEDIA.get(pkt[11], "Other"),
        "ink": ink,
        "tape": tape,
        "fg": fg,
        "bg": bg,
        "power": {
            0: "Full battery",
            1: "Half battery",
            2: "Low battery",
            3: "Charge battery",
            4: "AC power",
        }.get(pkt[6], "Power unknown"),
        "error": ", ".join(errors),
    }


def usb_device():
    # Neither an offline PNG nor a simulated editor should read local printer settings.
    serial = os.environ.get("PTOUCH_SERIAL")
    if not serial and SERIAL_FILE.is_file():
        serial = SERIAL_FILE.read_text().strip()
    devices = []
    for lp in Path("/sys/class/usbmisc").glob("lp*"):
        device = lp / "device"
        if "MDL:PT-P950NW;" in (device / "ieee1284_id").read_text() and (
            not serial or (device / "../serial").read_text().strip() == serial
        ):
            devices.append(Path("/dev/usb") / lp.name)
    if len(devices) > 1:
        raise ValueError("Select one PT-P950NW using PTOUCH_SERIAL.")
    if devices:
        return devices[0]
    raise ValueError("Connect the PT-P950NW by USB and turn it on.")


def status():
    """Read the cassette only while the print queue is idle."""
    try:
        return _read_device()
    except PermissionError as exc:
        raise ValueError(
            "USB access denied. Check the printer access rule and reconnect the printer."
        ) from exc
    except FileNotFoundError as exc:
        if exc.filename == "/usr/bin/lpstat":
            raise ValueError("Install the CUPS client tools to read the print queue.") from exc
        raise ValueError("Printer disconnected. Check USB and refresh.") from exc
    except subprocess.TimeoutExpired as exc:
        raise ValueError("The print queue did not respond. Check CUPS and refresh.") from exc


def _read_device():
    node = usb_device()
    jobs = subprocess.run(
        ["/usr/bin/lpstat", "-o", QUEUE], capture_output=True, timeout=4, check=False
    )
    if jobs.returncode:
        raise ValueError(f"Cannot read the {QUEUE} queue. Check the printer name and CUPS setup.")
    if jobs.stdout.strip():
        raise ValueError("Wait for the print queue to finish, then refresh.")
    with open(node, "r+b", buffering=0, opener=lambda p, f: os.open(p, f | os.O_NONBLOCK)) as dev:
        if dev.write(b"\x1biS") != 3:
            raise ValueError("Printer busy. Refresh in a moment.")
        until = time.monotonic() + 3
        pkt = b""
        while (
            time.monotonic() < until
            and select.select([dev], [], [], max(0, until - time.monotonic()))[0]
        ):
            chunk = dev.read(32 - len(pkt))
            if not chunk:
                time.sleep(0.01)
                continue
            pkt += chunk
            if len(pkt) == 32:
                if pkt[18] in (0, 2):
                    return decode(pkt)
                pkt = b""
    raise ValueError("No USB reply. Check the cable and refresh.")


def detect(read_status=None):
    result = (read_status or status)()
    if result["error"]:
        raise ValueError(result["error"])
    return result["width"]


def submit(image, width, copies=1, check_width=True, *, high_res=False, send=None):
    """Send copies as pages of one job, with one initialization and final feed."""
    if type(copies) is not int or not 1 <= copies <= 20:
        raise ValueError("Choose 1–20 copies.")
    pages = (
        raster(image, width, check_width, first=n == 0, last=n == copies - 1, high_res=high_res)
        for n in range(copies)
    )
    return (send or spool)(input=b"".join(pages))


class SubmissionUncertain(OSError):
    """The job may have reached the printer. Repeating it could print duplicate labels."""


def spool(**source):
    usb_device()
    missing = "No receipt from CUPS. Check the system print queue before retrying."
    try:
        result = subprocess.run(
            ["/usr/bin/lp", "-d", QUEUE, "-o", "raw", "-n", "1", "-t", "P-touch label", "-"],
            **source,
            capture_output=True,
            timeout=60,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise SubmissionUncertain(missing) from exc
    if result.returncode < 0:
        raise SubmissionUncertain(missing)
    if result.returncode:
        raise ValueError(
            result.stderr.decode(errors="replace").strip() or "CUPS rejected the print job."
        )
    receipt = result.stdout.decode(errors="replace").strip()
    if not receipt:
        raise SubmissionUncertain(missing)
    return receipt
