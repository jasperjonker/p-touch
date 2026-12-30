"""Find PT-P950NW printers without probing hosts or switching Wi-Fi networks."""

import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from ipaddress import IPv4Address

from .network import validate_host

SERVICE = "_pdl-datastream._tcp"
DIRECT = re.compile(r"DIRECT-[A-Za-z0-9]{5}_PT-P950NW")
MODEL = re.compile(r"(?<![a-z0-9])PT-P950NW(?![a-z0-9])", re.IGNORECASE)


def _output(*args, timeout=5):
    """Both discovery tools are optional. One can work without the other."""
    try:
        return subprocess.run(
            args,
            check=True,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            env={**os.environ, "LC_ALL": "C"},
            timeout=timeout,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None


def _address(value):
    try:
        ip = IPv4Address(validate_host(value))
    except ValueError:
        return None
    return None if ip.is_loopback else str(ip)


def _advertised(lines):
    for line in lines.splitlines():
        fields = line.split(";", 9)
        if len(fields) < 9 or fields[0] != "=" or fields[2] != "IPv4":
            continue
        if fields[4] != SERVICE or fields[8] != "9100":
            continue
        # Avahi escapes bytes in the instance name using decimal codes.
        name = re.sub(
            rb"\\([0-9]{3})",
            lambda m: bytes([int(m[1])]) if int(m[1]) <= 255 else b"?",
            fields[3].encode(),
        ).decode(errors="replace")
        if not MODEL.search(name) and (len(fields) < 10 or not MODEL.search(fields[9])):
            continue
        if host := _address(fields[7]):
            yield host, name if name.isprintable() and name else "Brother PT-P950NW"


def _direct(rescan):
    networks = _output(
        "nmcli",
        "-t",
        "-f",
        "DEVICE,IN-USE,SSID",
        "device",
        "wifi",
        "list",
        "--rescan",
        "yes" if rescan else "auto",
        timeout=10,
    )
    printers = {}
    visible, connected = set(), set()
    for line in (networks or "").splitlines():
        fields = line.split(":", 2)
        if len(fields) != 3 or not DIRECT.fullmatch(fields[2]):
            continue
        interface, active, ssid = fields
        visible.add(ssid)
        if active == "*":
            connected.add(ssid)
            options = _output("nmcli", "-g", "DHCP4.OPTION", "device", "show", interface)
            server = re.search(r"\bdhcp_server_identifier = ([0-9.]+)(?![\w.])", options or "")
            if server and (host := _address(server[1])):
                printers[host] = ssid
    return printers, visible - connected, connected


def discover(*, rescan=False):
    """Offer advertised raw printers and distinguish nearby Direct networks."""
    with ThreadPoolExecutor(max_workers=1) as pool:
        direct = pool.submit(_direct, rescan)
        services = _output("avahi-browse", "-rtpk", SERVICE)
        printers = dict(_advertised(services or ""))
        joined, nearby, connected = direct.result()
    printers.update(joined)

    results = {
        "printers": [{"name": name, "host": host} for host, name in sorted(printers.items())],
        "nearby": sorted(nearby),
    }
    if connected and not printers:
        results["message"] = "Waiting for a Wireless Direct address. Try Search again in a moment."
    elif services is None and not printers:
        results["message"] = "Network printer search is unavailable. Enter an address below."
    return results
