"""Select one physical USB device. No driver installation, network probes or fallback queues."""

import ctypes
import os
import re
import subprocess
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit
from uuid import UUID

from .media import PROFILE


@dataclass(frozen=True)
class Port:
    serial: str
    backend: str
    path: str = ""
    queue: str = ""


def _linux_ports():
    for lp in Path("/sys/class/usbmisc").glob("lp*"):
        device = lp / "device"
        try:
            if f"MDL:{PROFILE.model};" not in (device / "ieee1284_id").read_text():
                continue
            serial = (device / "../serial").read_text().strip()
        except FileNotFoundError:
            continue
        if serial:
            yield Port(serial, "cups", f"/dev/usb/{lp.name}")


def queue_for(serial, names, preferred):
    """Reject network, ambiguous and wrong-unit CUPS destinations even with a familiar name."""
    matches = []
    for line in names.splitlines():
        label, _, value = line.partition(": ")
        if not label.startswith("device for "):
            continue
        uri = urlsplit(value)
        if (
            uri.scheme == "usb"
            and uri.hostname == "brother"
            and unquote(uri.path).strip("/").upper() == PROFILE.model
            and parse_qs(uri.query).get("serial") == [serial]
        ):
            matches.append(label.removeprefix("device for "))
    if preferred in matches:
        return preferred
    if not os.environ.get("PTOUCH_QUEUE") and len(matches) == 1:
        return matches[0]
    raise ValueError(
        "No matching CUPS USB queue for this printer. Check the queue URI and USB serial."
    )


def cups_port(port, preferred):
    result = subprocess.run(
        ["/usr/bin/lpstat", "-v"],
        capture_output=True,
        timeout=4,
        env={**os.environ, "LC_ALL": "C"},
        check=False,
    )
    if result.returncode:
        raise ValueError("Cannot read CUPS destinations. Check the print service.")
    name = queue_for(port.serial, result.stdout.decode(errors="replace"), preferred)
    return Port(port.serial, port.backend, port.path, name)


def _windows_paths():
    # GUID_DEVINTERFACE_USBPRINT, registered by Microsoft's usbprint.sys.
    guid = ctypes.create_string_buffer(UUID("28d78fad-5a12-11d1-ae5b-0000f803a8c2").bytes_le)
    cm = ctypes.WinDLL("cfgmgr32")
    for _ in range(3):
        count = ctypes.c_ulong()
        if cm.CM_Get_Device_Interface_List_SizeW(ctypes.byref(count), guid, None, 0):
            break
        buffer = ctypes.create_unicode_buffer(count.value)
        rc = cm.CM_Get_Device_Interface_ListW(guid, None, buffer, count, 0)
        if not rc:
            return buffer[:].rstrip("\x00").split("\x00")
        if rc != 0x1A:  # CR_BUFFER_SMALL if devices changed between calls
            break
    raise ValueError("Cannot list Windows USB printers. Reconnect the printer and refresh.")


def windows_ports(paths):
    pattern = re.compile(
        rf"#vid_{PROFILE.usb_vendor:04x}&pid_{PROFILE.usb_product:04x}(?:&[^#]*)?#([^#]+)#",
        re.IGNORECASE,
    )
    for path in paths:
        if match := pattern.search(path):
            yield Port(match[1].upper(), "usbprint", path)


def _libusb_devices():
    import libusb_package
    import usb.core

    backend = libusb_package.get_libusb1_backend()
    if not backend:
        raise ValueError("The USB library is missing. Reinstall P-touch Labels.")
    return usb.core.find(
        find_all=True, idVendor=PROFILE.usb_vendor, idProduct=PROFILE.usb_product, backend=backend
    )


def ports():
    if sys.platform == "win32":
        return list(windows_ports(_windows_paths()))
    if sys.platform.startswith("linux"):
        devices = list(_linux_ports())
        if devices:
            return devices
    # macOS and Linux hosts without usblp can use an unclaimed bulk interface.
    return [
        Port(device.serial_number, "libusb") for device in _libusb_devices() if device.serial_number
    ]


def select_port(serial, preferred):
    devices = [p for p in ports() if not serial or p.serial == serial]
    if len(devices) > 1:
        raise ValueError("More than one PT-P950NW is connected. Choose a USB serial number.")
    if not devices:
        raise ValueError("Connect the selected PT-P950NW by USB, turn it on and refresh.")
    port = devices[0]
    return cups_port(port, preferred) if port.backend == "cups" else port


@contextmanager
def _libusb_port(port):
    import usb.util

    device = next((d for d in _libusb_devices() if d.serial_number == port.serial), None)
    if device is None:
        raise ValueError("The selected USB printer disconnected.")
    try:
        interface = device.get_active_configuration()[(0, 0)]
        if interface.bInterfaceClass != 7:
            raise ValueError("The device is not in USB printer mode.")
        endpoints = {
            usb.util.endpoint_direction(ep.bEndpointAddress): ep
            for ep in interface
            if usb.util.endpoint_type(ep.bmAttributes) == usb.util.ENDPOINT_TYPE_BULK
        }
        if not all(
            direction in endpoints for direction in (usb.util.ENDPOINT_IN, usb.util.ENDPOINT_OUT)
        ):
            raise ValueError("The printer has no bidirectional USB interface.")
        usb.util.claim_interface(device, interface.bInterfaceNumber)

        def read(size, timeout):
            return bytes(endpoints[usb.util.ENDPOINT_IN].read(size, timeout=timeout))

        def write(data, timeout):
            return endpoints[usb.util.ENDPOINT_OUT].write(data, timeout=timeout)

        yield read, write
    finally:
        usb.util.dispose_resources(device)


@contextmanager
def _windows_port(port):
    import pywintypes
    import win32con
    import win32event
    import win32file

    # Keep the event and read buffer alive until completion, even on timeout.
    # A Windows OVERLAPPED can expose hEvent as an integer, not the owning PyHANDLE.
    def transfer(value, timeout, *, reading):
        pending = pywintypes.OVERLAPPED()
        event = win32event.CreateEvent(None, True, False, None)
        pending.hEvent = event
        try:
            if reading:
                buf = win32file.AllocateReadBuffer(value)
                win32file.ReadFile(handle, buf, pending)
            else:
                win32file.WriteFile(handle, value, pending)
            if win32event.WaitForSingleObject(event, timeout) != win32event.WAIT_OBJECT_0:
                win32file.CancelIo(handle)
                try:
                    win32file.GetOverlappedResult(handle, pending, True)
                except pywintypes.error:
                    pass
                raise TimeoutError("The USB printer did not respond.")
            count = win32file.GetOverlappedResult(handle, pending, False)
            return bytes(buf[:count]) if reading else count
        finally:
            event.Close()

    try:
        # Keep the handle exclusive so a spooler job cannot interrupt this exchange.
        handle = win32file.CreateFile(
            port.path,
            win32con.GENERIC_READ | win32con.GENERIC_WRITE,
            0,
            None,
            win32con.OPEN_EXISTING,
            win32con.FILE_FLAG_OVERLAPPED,
            None,
        )
        try:
            yield (
                lambda size, timeout: transfer(size, timeout, reading=True),
                lambda data, timeout: transfer(data, timeout, reading=False),
            )
        finally:
            handle.Close()
    except pywintypes.error as exc:
        raise OSError(
            f"Cannot use this Windows USB printer. Check access and the queue. {exc}"
        ) from exc


def open_direct(port):
    return _windows_port(port) if port.backend == "usbprint" else _libusb_port(port)


def direct_status(port):
    try:
        with open_direct(port) as (read, write):
            if write(b"\x1biS", 3000) != 3:
                raise ValueError("USB printer busy. Wait for other jobs to finish.")
            deadline = time.monotonic() + 3
            packet = bytearray()
            while time.monotonic() < deadline:
                packet.extend(
                    read(32 - len(packet), max(1, int((deadline - time.monotonic()) * 1000)))
                )
                if len(packet) == 32:
                    if packet[18] in (0, 2):
                        return PROFILE.decode(bytes(packet))
                    packet.clear()
    except OSError as exc:
        raise ValueError(
            f"USB printer unavailable. Check the cable, permissions and other jobs. {exc}"
        ) from exc
    raise ValueError("No USB reply. Check the cable and refresh.")


def direct_spool(port, *, input=None, stdin=None):
    from .printer import SubmissionUncertain

    started = False
    try:
        with open_direct(port) as (_, write):
            chunks = iter(lambda: stdin.read(16384), b"") if stdin is not None else (input,)
            for chunk in chunks:
                started = True
                if write(chunk, 60000) != len(chunk):
                    raise OSError("Incomplete USB transfer.")
    except Exception as exc:
        if started:
            raise SubmissionUncertain(
                "USB transfer interrupted. Check printed labels before retrying."
            ) from exc
        raise ValueError(
            f"Could not open the selected USB printer. Check the cable and queue. {exc}"
        ) from exc
    return "Job sent over USB. Check the printed labels."
