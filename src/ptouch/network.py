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
SNMP_PORT = 161
RASTER_PORT = 9100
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


# RFC 3805 Printer-MIB prtGeneralSerialNumber.1 is optional on this model.
SERIAL_OID = (1, 3, 6, 1, 2, 1, 43, 5, 1, 1, 17, 1)


async def _query(address, *, identity=False):
    from pysnmp.hlapi.v1arch.asyncio import (
        CommunityData,
        SnmpDispatcher,
        UdpTransportTarget,
        get_cmd,
    )
    from pysnmp.proto.api import v1

    target = await UdpTransportTarget.create((address, SNMP_PORT), timeout=1.5, retries=1)
    with SnmpDispatcher() as dispatcher:
        problem, error, _, values = await get_cmd(
            dispatcher, CommunityData("public", mpModel=0), target, (STATUS_OID, None)
        )
    if problem or error or len(values) != 1:
        raise ValueError(f"No printer status from {address}. Check the connection and SNMP access.")
    oid, value = values[0]
    if tuple(oid) != STATUS_OID or not isinstance(value, v1.OctetString):
        raise ValueError(f"Unexpected SNMP reply from {address}. Check the printer address.")
    packet = value.asOctets()
    if not identity:
        return packet
    unit = ""
    # A device may implement only Brother status. Leave identity explicitly unavailable.
    with SnmpDispatcher() as dispatcher:
        problem, error, _, values = await get_cmd(
            dispatcher, CommunityData("public", mpModel=0), target, (SERIAL_OID, None)
        )
    if not problem and not error and len(values) == 1:
        oid, value = values[0]
        if tuple(oid) == SERIAL_OID and isinstance(value, v1.OctetString):
            candidate = value.asOctets().decode("ascii", errors="replace").strip()
            if re.fullmatch(r"[a-zA-Z0-9_-]{4,64}", candidate):
                unit = candidate
    return packet, unit


def status(host, *, identity=False):
    from pysnmp.error import PySnmpError

    try:
        host = validate_host(host)
        address = validate_host(socket.gethostbyname(host))
        if identity:
            packet, unit = asyncio.run(_query(address, identity=True))
        else:
            packet = asyncio.run(_query(address))
    except (OSError, PySnmpError) as exc:
        raise ValueError(f"Cannot reach {host}. Check the printer address and network.") from exc
    device = decode(packet)
    if packet[18] not in (0, 2):
        raise ValueError(f"Unexpected PT-P950NW status from {address}. Refresh before printing.")
    # Pin delivery to the IP that supplied this cassette status. A DNS change
    # during confirmation also invalidates the editor's previous snapshot.
    if identity:
        device["unit"] = unit
    return {**device, "address": address}


def spool(address, *, input=None, stdin=None):
    """Stream one complete raster job. TCP does not provide a printed receipt."""
    try:
        connection = socket.create_connection((address, RASTER_PORT), timeout=5)
    except OSError as exc:
        raise ValueError(
            f"Cannot connect to {address} on TCP port 9100. Check the network."
        ) from exc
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
    return f"Sent to {address} over the network. Check the printed output."
