"""PT-P950NW network access. Brother specifies SNMP for status and TCP for jobs."""

import asyncio
import os
import re
import socket
from ipaddress import IPv4Address
from pathlib import Path
from tempfile import NamedTemporaryFile

from .printer import CONFIG, SubmissionUncertain, decode

HOST_FILE = CONFIG / "printer-host.txt"
# Brother Developer Centre, Command Reference, "How do I get the status via a network?"
STATUS_OID = (1, 3, 6, 1, 4, 1, 2435, 3, 3, 9, 1, 6, 1, 0)


def validate_host(host):
    """Accept an IPv4 address or DNS name, without a scheme, port or credentials."""
    host = host.strip()
    invalid = "Enter the printer’s IPv4 address or hostname, without a port or URL."
    if re.fullmatch(r"[0-9.]+", host):
        try:
            address = IPv4Address(host)
        except ValueError as exc:
            raise ValueError(invalid) from exc
        if address.is_multicast or address.is_unspecified or int(address) == 0xFFFFFFFF:
            raise ValueError(invalid)
    elif len(host) > 253 or not all(
        re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", part)
        for part in host.removesuffix(".").split(".")
    ):
        raise ValueError(invalid)
    return host


def default_host():
    """Default to USB only when neither the environment nor a saved host is set."""
    host = os.environ.get("PTOUCH_HOST")
    if host is None:
        try:
            host = HOST_FILE.read_text(encoding="utf-8")
        except FileNotFoundError:
            return ""
    return validate_host(host)


def remember(host):
    if not host:
        HOST_FILE.unlink(missing_ok=True)
        return
    HOST_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with NamedTemporaryFile("w", dir=HOST_FILE.parent, delete=False) as file:
            temp = Path(file.name)
            file.write(host + "\n")
        temp.replace(HOST_FILE)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


async def _query(address):
    from pysnmp.hlapi.v1arch.asyncio import (
        CommunityData,
        SnmpDispatcher,
        UdpTransportTarget,
        get_cmd,
    )
    from pysnmp.proto.api import v1

    target = await UdpTransportTarget.create((address, 161), timeout=1.5, retries=1)
    with SnmpDispatcher() as dispatcher:
        problem, error, _, values = await get_cmd(
            dispatcher, CommunityData("public", mpModel=0), target, (STATUS_OID, None)
        )
    if problem or error or len(values) != 1:
        raise ValueError(f"No printer status from {address}. Check Wi-Fi and SNMP access.")
    oid, value = values[0]
    if tuple(oid) != STATUS_OID or not isinstance(value, v1.OctetString):
        raise ValueError(f"Unexpected SNMP reply from {address}. Check the printer address.")
    return value.asOctets()


def status(host):
    from pysnmp.error import PySnmpError

    try:
        host = validate_host(host)
        address = validate_host(socket.gethostbyname(host))
        packet = asyncio.run(_query(address))
    except (OSError, PySnmpError) as exc:
        raise ValueError(f"Cannot reach {host}. Check the printer address and Wi-Fi.") from exc
    device = decode(packet)
    if packet[18] not in (0, 2):
        raise ValueError(f"Unexpected PT-P950NW status from {address}. Refresh before printing.")
    if packet[18] == 2 and not device["error"]:
        device["error"] = "Printer reported an error. Check the printer and refresh."
    # Pin delivery to the IP that supplied this cassette status. A DNS change
    # during confirmation also invalidates the editor's previous snapshot.
    return {**device, "address": address}


def spool(address, *, input=None, stdin=None):
    """Stream one complete raster job. TCP does not provide a printed receipt."""
    try:
        connection = socket.create_connection((address, 9100), timeout=5)
    except OSError as exc:
        raise ValueError(f"Cannot connect to {address} on TCP port 9100. Check Wi-Fi.") from exc
    try:
        with connection:
            connection.settimeout(60)
            if stdin is None:
                connection.sendall(input)
            else:
                while chunk := stdin.read(65536):
                    connection.sendall(chunk)
            connection.shutdown(socket.SHUT_WR)
    except OSError as exc:
        raise SubmissionUncertain(
            f"Transfer to {address} interrupted. Check the printer for labels before retrying."
        ) from exc
    return f"Sent to {address} over Wi-Fi."
