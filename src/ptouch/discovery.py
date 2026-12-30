"""Find PT-P950NW printers without probing hosts or switching Wi-Fi networks."""

import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from ipaddress import IPv4Address
from threading import Lock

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
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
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


def _bonjour():
    """System-independent DNS-SD fallback. Only look up advertised printing services."""
    from zeroconf import IPVersion, ServiceBrowser, ServiceStateChange, Zeroconf

    kind = SERVICE + ".local."
    instances = set()
    lock = Lock()

    def changed(zeroconf, service_type, name, state_change):
        with lock:
            if state_change == ServiceStateChange.Removed:
                instances.discard(name)
            else:
                instances.add(name)

    matches = {}
    with Zeroconf(ip_version=IPVersion.V4Only) as client:
        browser = ServiceBrowser(client, kind, handlers=[changed])
        try:
            time.sleep(1.25)
            with lock:
                names = sorted(instances, key=lambda name: not bool(MODEL.search(name)))
            deadline = time.monotonic() + 2.5
            for name in names:
                if time.monotonic() >= deadline:
                    break
                info = client.get_service_info(kind, name, timeout=450)
                if not info or info.port != 9100:
                    continue
                title = name.removesuffix("." + kind)
                descriptions = " ".join(
                    (v or b"").decode(errors="replace") for v in info.properties.values()
                )
                if not MODEL.search(title) and not MODEL.search(descriptions):
                    continue
                for address in info.parsed_addresses(IPVersion.V4Only):
                    if host := _address(address):
                        matches[host] = title if title.isprintable() else "Brother PT-P950NW"
        finally:
            browser.cancel()
    return matches


def _windows_dhcp(connected):
    # Match the active profile and its interface index. Do not assume a universal
    # Direct address or send unrelated network names to the editor.
    query = (
        "Get-NetConnectionProfile | Where-Object { $_.Name -match "
        "'^DIRECT-[a-zA-Z0-9]{5}_PT-P950NW$' } | ForEach-Object { "
        "$name=$_.Name; $idx=$_.InterfaceIndex; "
        "Get-CimInstance Win32_NetworkAdapterConfiguration -Filter "
        '"InterfaceIndex = $idx AND IPEnabled = True" | ForEach-Object { '
        "Write-Output ($name + ' ' + $_.DHCPServer) } }"
    )
    result = _output("powershell.exe", "-NoProfile", "-NonInteractive", "-Command", query)
    devices = {}
    for line in (result or "").splitlines():
        name, _, server = line.strip().partition(" ")
        if name in connected and (host := _address(server)):
            devices[host] = name
    return devices


def _platform_direct():
    # Joining still happens in the OS Wi-Fi panel. Resolve only active Direct adapters.
    pattern = rf"(?<![\w-]){DIRECT.pattern}(?![\w-])"
    if sys.platform == "win32":
        visible = _output("netsh", "wlan", "show", "networks") or ""
        current = _output("netsh", "wlan", "show", "interfaces") or ""
        connected = set(re.findall(pattern, current))
        devices = _windows_dhcp(connected) if connected else {}
    else:
        visible = (
            _output("/usr/sbin/system_profiler", "SPAirPortDataType", "-json", timeout=8) or ""
        )
        hardware = _output("/usr/sbin/networksetup", "-listallhardwareports") or ""
        wifi = re.findall(r"Hardware Port: (?:Wi-Fi|AirPort)\s+Device: (en\d+)", hardware)
        connected, devices = set(), {}
        for interface in wifi or ["en0"]:
            current = _output("/usr/sbin/networksetup", "-getairportnetwork", interface) or ""
            if match := re.search(pattern, current):
                connected.add(match[0])
                server = _output("/usr/sbin/ipconfig", "getoption", interface, "server_identifier")
                if server and (host := _address(server.strip())):
                    devices[host] = match[0]
    return devices, set(re.findall(pattern, visible)) - connected, connected


def _direct(rescan):
    if sys.platform in ("darwin", "win32"):
        return _platform_direct()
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
        services = (
            _output("avahi-browse", "-rtpk", SERVICE) if sys.platform.startswith("linux") else None
        )
        printers = dict(_advertised(services or ""))
        joined, nearby, connected = direct.result()
    printers.update(joined)
    if services is None:
        try:
            printers = {**_bonjour(), **printers}
        except (OSError, RuntimeError, ValueError):
            pass

    results = {
        "printers": [{"name": name, "host": host} for host, name in sorted(printers.items())],
        "nearby": sorted(nearby),
    }
    if connected and not printers:
        results["message"] = "Waiting for a Wireless Direct address. Try Search again in a moment."
    elif services is None and not printers:
        results["message"] = "Network printer search is unavailable. Enter an address below."
    return results
