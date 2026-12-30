"""Exercise the transport adapters with local sockets and simulated USB endpoints.

Both ports are assigned by the OS. Nothing is sent to a physical printer.
"""

import sys
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from select import select
from socket import AF_INET, SOCK_DGRAM, SOCK_STREAM, socket
from unittest.mock import patch
from uuid import uuid4

from pyasn1.codec.ber import decoder, encoder
from pysnmp.proto.api import v1

from ptouch import network
from ptouch.jobs import prepare_job, submit_confirmed
from ptouch.resources import example

LOCAL = "127.0.0.1"


def status_reply(udp, width):
    packet = bytearray(32)
    packet[:5] = b"\x80\x20B0p"
    packet[6] = 4
    packet[10:12] = bytes([width, 1])
    packet[24:26] = b"\x06\x08"
    for key, value in ((network.STATUS_OID, bytes(packet)), (network.SERIAL_OID, b"SIMULATED")):
        message, peer = udp.recvfrom(4096)
        assert peer[0] == LOCAL
        request, tail = decoder.decode(message, asn1Spec=v1.Message())
        assert not tail and v1.apiMessage.get_community(request).asOctets() == b"public"
        pdu = v1.apiMessage.get_pdu(request)
        assert isinstance(pdu, v1.GetRequestPDU)
        [(oid, _)] = v1.apiPDU.get_varbinds(pdu)
        assert tuple(oid) == key
        response = v1.apiMessage.get_response(request)
        v1.apiPDU.set_varbinds(v1.apiMessage.get_pdu(response), [(oid, v1.OctetString(value))])
        udp.sendto(encoder.encode(response), peer)


def receive(tcp):
    conn, peer = tcp.accept()
    with conn:
        assert peer[0] == LOCAL
        conn.settimeout(6)
        return b"".join(iter(lambda: conn.recv(65536), b""))


def check_windows_usb():
    """Validate the actual overlapped read, write and cancellation code with a local pipe."""
    import win32file
    import win32pipe

    from ptouch.usb_transport import Port, open_direct

    print("Checking Windows USB transfers on a local pipe", flush=True)
    path = rf"\\.\pipe\ptouch-simulation-{uuid4()}"
    port = Port("SIMULATED", "usbprint", path)
    server = win32pipe.CreateNamedPipe(
        path,
        win32pipe.PIPE_ACCESS_DUPLEX,
        win32pipe.PIPE_TYPE_BYTE
        | win32pipe.PIPE_READMODE_BYTE
        | win32pipe.PIPE_WAIT
        | 0x8,  # PIPE_REJECT_REMOTE_CLIENTS
        1,
        65536,
        65536,
        1000,
        None,
    )
    try:
        # Opening the client synchronously connects it to the one waiting server instance.
        with open_direct(port) as (read, write):
            command = b"\x1biS"
            assert write(command, 3000) == len(command)
            assert win32file.ReadFile(server, len(command))[1] == command
            response = bytes(range(32))
            win32file.WriteFile(server, response)
            assert read(5, 3000) + read(27, 3000) == response
            try:
                read(1, 50)
            except TimeoutError:
                pass
            else:
                raise AssertionError("A pending USB read should have timed out.")
            # A timed-out request must not consume a byte from the next reply.
            win32file.WriteFile(server, b"x")
            assert read(1, 3000) == b"x"
            payload = bytes(range(256)) * 64
            assert write(payload, 3000) == len(payload)
            assert win32file.ReadFile(server, len(payload))[1] == payload
    finally:
        server.Close()
    print("Windows USB adapter loopback passed", flush=True)


def check_loopback():
    if sys.platform == "win32":
        check_windows_usb()
    print("Loopback SNMP status, cassette swap and six-label TCP stream", flush=True)
    with socket(AF_INET, SOCK_DGRAM) as udp, socket(AF_INET, SOCK_STREAM) as tcp:
        for endpoint in (udp, tcp):
            endpoint.bind((LOCAL, 0))
            endpoint.settimeout(6)
        tcp.listen(1)
        with (
            patch.object(network, "SNMP_PORT", udp.getsockname()[1]),
            patch.object(network, "RASTER_PORT", tcp.getsockname()[1]),
            ThreadPoolExecutor(max_workers=2) as workers,
        ):

            def read(width):
                reply = workers.submit(status_reply, udp, width)
                device = network.status(LOCAL, identity=True)
                reply.result()
                return device

            expected = read(9)
            assert expected["unit"] == "SIMULATED" and expected["width"] == 9
            send = partial(network.spool, LOCAL)
            design = example("cables")
            job = prepare_job(
                [{"doc": design, "width": 9, "copies": 1}], 9, True, media="Laminated"
            )
            with job.stream as stream:
                assert job.count == 6
                try:
                    submit_confirmed(job, expected, partial(read, 12), send)
                except ValueError as exc:
                    assert "status changed" in str(exc)
                else:
                    raise AssertionError("The cassette change should have stopped the job.")
                assert stream.tell() == 0 and not select([tcp], [], [], 0)[0]
                wire = workers.submit(receive, tcp)
                receipt = submit_confirmed(job, read(9), partial(read, 9), send)
                stream.seek(0)
                assert wire.result() == stream.read()
                assert LOCAL in receipt and not select([tcp], [], [], 0)[0]
    print("Loopback status and exact job bytes passed", flush=True)


if __name__ == "__main__":
    check_loopback()
