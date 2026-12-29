"""Brother PT-P950NW, raster command reference v1.02, pp. 20, 24–30, 33–40."""
import os
from pathlib import Path
import select
import struct
import subprocess
import time
from PIL import Image, ImageOps

QUEUE = os.environ.get("PTOUCH_QUEUE", "PT-P950NW")
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "ptouch-labels"
SERIAL_FILE = CONFIG / "printer-serial.txt"
SERIAL = os.environ.get("PTOUCH_SERIAL") or (SERIAL_FILE.read_text().strip() if SERIAL_FILE.is_file() else None)
DPM = 360 / 25.4
TAPE = {4: (48, 48, 264), 6: (84, 64, 256), 9: (128, 106, 235),
        12: (170, 150, 213), 18: (256, 234, 171), 24: (340, 320, 128),
        36: (512, 454, 61)}
FEED = 28
COLORS = {
    1: ("White", "#ffffff"), 2: ("Other", None), 3: ("Clear", "#e2e7ea"),
    4: ("Red", "#d52227"), 5: ("Blue", "#1454b6"), 6: ("Yellow", "#ffdf30"),
    7: ("Green", "#1d9b62"), 8: ("Black", "#121315"), 9: ("Clear", "#65717b"),
    10: ("Gold", "#c7a650"), 32: ("Matte white", "#fafafa"), 33: ("Matte clear", "#e1e7eb"),
    34: ("Matte silver", "#b6babe"), 35: ("Satin gold", "#cfb671"), 36: ("Satin silver", "#c9cbcf"),
    48: ("Dark blue", "#11397b"), 49: ("Dark red", "#ad1525"),
    64: ("Fluorescent orange", "#ff7435"), 65: ("Fluorescent yellow", "#edff26"),
    80: ("Berry pink", "#f39fc0"), 81: ("Light gray", "#cacaca"), 82: ("Lime green", "#c3ed61"),
    96: ("Yellow", "#fdde52"), 97: ("Pink", "#ee9bb5"), 98: ("Blue", "#3280c7"),
    112: ("White", "#fff"), 144: ("White", "#fff"), 145: ("Yellow", "#ffdf30"),
    240: ("Cleaning", None), 241: ("Stencil", None), 255: ("Incompatible", None)}
MEDIA = {0: "No tape", 1: "Laminated", 3: "Non-laminated", 4: "Fabric", 17: "Heat shrink 2:1",
         19: "FLe", 20: "Flexible ID", 21: "Satin", 23: "Heat shrink 3:1", 255: "Incompatible"}
ERRORS = ["No cassette", "Tape empty", "Cutter jam", "Weak battery", "In use", "Error 1.5",
          "Check adapter voltage", "Error 1.7", "Wrong tape", "Buffer full", "Communication error",
          "Communication buffer full", "Cover open", "Overheating", "Mark not detected", "System error"]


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
    return dict(width=pkt[10], media=MEDIA.get(pkt[11], "Other"), ink=ink, tape=tape,
                fg=fg, bg=bg, power={0:"Full battery", 1:"Half battery", 2:"Low battery",
                3:"Charge battery", 4:"AC power"}.get(pkt[6], "Power unknown"), error=", ".join(errors))


def usb_device():
    devices = []
    for lp in Path("/sys/class/usbmisc").glob("lp*"):
        device = lp / "device"
        if ("MDL:PT-P950NW;" in (device / "ieee1284_id").read_text()
                and (not SERIAL or (device / "../serial").read_text().strip() == SERIAL)):
            devices.append(Path("/dev/usb") / lp.name)
    if len(devices) > 1:
        raise ValueError("Select one PT-P950NW using PTOUCH_SERIAL.")
    if devices:
        return devices[0]
    raise ValueError("Connect the PT-P950NW by USB and turn it on.")


def status():
    node = usb_device()
    jobs = subprocess.run(["/usr/bin/lpstat", "-o", QUEUE], capture_output=True, timeout=4)
    if jobs.stdout.strip():
        raise ValueError("Wait for the print queue to finish, then refresh.")
    with open(node, "r+b", buffering=0, opener=lambda p, f: os.open(p, f | os.O_NONBLOCK)) as dev:
        if dev.write(b"\x1biS") != 3:
            raise ValueError("Printer busy. Refresh in a moment.")
        until = time.monotonic() + 3
        pkt = b""
        while time.monotonic() < until and select.select([dev], [], [], max(0, until - time.monotonic()))[0]:
            chunk = dev.read(32 - len(pkt))
            if not chunk:
                time.sleep(.01)
                continue
            pkt += chunk
            if len(pkt) == 32:
                if pkt[18] in (0, 2):
                    return decode(pkt)
                pkt = b""
    raise ValueError("No USB reply. Check the cable and refresh.")


def detect():
    result = status()
    if result["error"]:
        raise ValueError(result["error"])
    return result["width"]


def supports_high_res(device):
    return bool(device and device["media"] == "Laminated" and device["ink"] == "Black"
                and device["power"] == "AC power" and not device["error"])


def raster(image, width, check_width=True, *, first=True, last=True, high_res=False):
    paper, printable, offset = TAPE[width]
    pad = (paper - printable) // 2
    feed = FEED * (2 if high_res else 1)
    cropped = image.crop((feed, pad, image.width-feed, pad+printable))
    lines = Image.new("1", (560, cropped.width), 0)
    lines.paste(ImageOps.invert(cropped).transpose(Image.Transpose.TRANSPOSE), (offset, 0))
    data = lines.tobytes()
    # The compact test checks standard tape type only. A normal job checks width.
    flag = 0x04 if check_width else 0x02
    # High resolution uses laminated media 09h and bit 6 of ESC i K (pp. 33, 36).
    media, mode = (0x09, 0x48) if high_res else (0, 0x08)
    if high_res:
        flag |= 0x02
    # Brother raster reference pp. 5–6, 34. Initialize once per job.
    job = bytearray(200) + b"\x1b@" if first else bytearray()
    page = 2 if last else (0 if first else 1)
    job += b"\x1bia\x01\x1biz" + struct.pack("<BBBBIBB", flag, media, width, 0, lines.height, page, 0)
    job += b"\x1biM\x40\x1biA\x01\x1biK" + bytes([mode]) + b"\x1bid" + struct.pack("<H", feed) + b"M\x00"
    for i in range(0, len(data), 70):
        job += b"G\x46\x00" + data[i:i+70]
    job += b"\x1a" if last else b"\x0c"
    return bytes(job)


def submit(image, width, copies=1, check_width=True, *, high_res=False):
    return spool(copies, input=raster(image, width, check_width, high_res=high_res))


def spool(copies=1, **source):
    usb_device()
    if not 1 <= copies <= 20:
        raise ValueError("Choose 1–20 copies.")
    result = subprocess.run(["/usr/bin/lp", "-d", QUEUE, "-o", "raw", "-n", str(copies),
                             "-t", "P-touch label", "-"], **source, capture_output=True, timeout=60)
    if result.returncode:
        raise ValueError(result.stderr.decode().strip())
    return result.stdout.decode().strip()
