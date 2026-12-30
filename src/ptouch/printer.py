"""Brother PT-P950NW, raster command reference v1.02, pp. 20, 24–30, 33–40."""

import os
import select
import subprocess
import time

from platformdirs import user_config_path

from .media import DPM, FEED, PROFILE, TAPE, supports_high_res
from .raster import raster
from .usb_transport import direct_spool, direct_status, select_port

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
CONFIG = user_config_path("ptouch-labels", appauthor=False)
SERIAL_FILE = CONFIG / "printer-serial.txt"
decode = PROFILE.decode


def usb_device(serial=None):
    if serial is None:
        serial = os.environ.get("PTOUCH_SERIAL")
        if not serial and SERIAL_FILE.is_file():
            serial = SERIAL_FILE.read_text().strip()
    return select_port(serial, QUEUE)


def status(serial=None):
    """Read the cassette only while the print queue is idle."""
    try:
        port = usb_device(serial)
        device = _read_device(port) if port.backend == "cups" else direct_status(port)
        return {**device, "unit": port.serial, "queue": port.queue, "backend": port.backend}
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


def _read_device(port):
    node = port.path
    jobs = subprocess.run(
        ["/usr/bin/lpstat", "-o", port.queue], capture_output=True, timeout=4, check=False
    )
    if jobs.returncode:
        raise ValueError(
            f"Cannot read the {port.queue} queue. Check the printer name and CUPS setup."
        )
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


def spool(*, serial=None, queue=None, **source):
    port = usb_device(serial)
    if queue is not None and queue != port.queue:
        raise ValueError("USB queue changed. Refresh the selected printer before printing.")
    if port.backend != "cups":
        return direct_spool(port, **source)
    missing = "No receipt from CUPS. Check the system print queue before retrying."
    try:
        result = subprocess.run(
            ["/usr/bin/lp", "-d", port.queue, "-o", "raw", "-n", "1", "-t", "P-touch label", "-"],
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
