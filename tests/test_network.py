"""Exercise Wi-Fi status, submission and settings without contacting a printer."""

import io
import os
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pysnmp.hlapi.v1arch import asyncio as snmp
from pysnmp.proto import errind
from pysnmp.proto.api import v1

from ptouch import network
from ptouch.printer import SubmissionUncertain

HOST = "printer.local"
ADDRESS = "192.0.2.7"
OID = (1, 3, 6, 1, 4, 1, 2435, 3, 3, 9, 1, 6, 1, 0)


def packet(model=0x70, status=0, phase=0):
    data = bytearray(32)
    data[:5] = bytes([0x80, 0x20, 0x42, 0x30, model])
    data[6] = 4
    data[10:12] = bytes([9, 1])
    data[18:20] = bytes([status, phase])
    data[24:26] = bytes([6, 8])
    return v1.OctetString(bytes(data))


class NetworkStatus(unittest.TestCase):
    def setUp(self):
        self.resolve = self.enterContext(patch("socket.gethostbyname", return_value=ADDRESS))
        self.target = self.enterContext(patch.object(snmp.UdpTransportTarget, "create"))
        self.send = self.enterContext(patch.object(snmp.SnmpDispatcher, "send_pdu", autospec=True))

    def reply(self, value, oid=OID, problem=None):
        # Keep the real SNMP GET and response decoding. Replace only network I/O.
        def respond(dispatcher, auth, target, request, cbFun, cbCtx):
            response = v1.apiPDU.get_response(request)
            v1.apiPDU.set_varbinds(response, [(oid, value)])
            cbFun(dispatcher, None, problem, response, cbCtx)

        self.send.side_effect = respond

    def test_snmp_v1_binary_status(self):
        self.reply(packet())
        device = network.status(HOST)
        self.resolve.assert_called_once_with(HOST)
        self.assertEqual(self.target.await_args.args, ((ADDRESS, 161),))
        _, auth, target, request = self.send.call_args.args
        self.assertEqual((auth.communityName, auth.mpModel), ("public", 0))
        self.assertIs(target, self.target.return_value)
        self.assertIsInstance(request, v1.GetRequestPDU)
        [(oid, _)] = v1.apiPDU.get_varbinds(request)
        self.assertEqual(tuple(oid), OID)
        self.assertEqual(device["address"], ADDRESS)
        self.assertEqual((device["width"], device["ink"], device["tape"]), (9, "Black", "Yellow"))
        self.assertEqual(device["error"], "")

    def test_optional_printer_identity_is_read_from_same_target(self):
        def respond(dispatcher, auth, target, request, cbFun, cbCtx):
            [(oid, _)] = v1.apiPDU.get_varbinds(request)
            self.assertIs(target, self.target.return_value)
            value = packet() if tuple(oid) == OID else v1.OctetString(b"UNIT0004")
            response = v1.apiPDU.get_response(request)
            v1.apiPDU.set_varbinds(response, [(oid, value)])
            cbFun(dispatcher, None, None, response, cbCtx)

        self.send.side_effect = respond
        self.assertEqual(network.status(HOST, identity=True)["unit"], "UNIT0004")
        self.assertEqual(self.send.call_count, 2)
        [(oid, _)] = v1.apiPDU.get_varbinds(self.send.call_args.args[-1])
        self.assertEqual(tuple(oid), network.SERIAL_OID)
        self.reply(packet())
        self.assertEqual(network.status(HOST, identity=True)["unit"], "")

    def test_bad_replies(self):
        for value, oid in [
            (packet(model=0x71), OID),
            (packet(status=6), OID),
            (packet(), OID[:-1] + (1,)),
            (v1.OctetString(b"short"), OID),
            (v1.Integer(1), OID),
        ]:
            with self.subTest(value=value, oid=oid), self.assertRaises(ValueError):
                self.reply(value, oid)
                network.status(HOST)

    def test_timeout(self):
        self.reply(packet(), problem=errind.requestTimedOut)
        with self.assertRaisesRegex(ValueError, "SNMP"):
            network.status(HOST)

    def test_non_unicast_dns_result_is_rejected_before_query(self):
        for address in ("0.0.0.0", "224.0.0.1", "255.255.255.255"):
            self.resolve.return_value = address
            with self.subTest(address=address), self.assertRaises(ValueError):
                network.status(HOST)
        self.send.assert_not_called()

    def test_error_and_printing_block_submission(self):
        self.reply(packet(status=2))
        self.assertTrue(network.status(HOST)["error"])
        self.reply(packet(phase=1))
        self.assertIn("Printing", network.status(HOST)["error"])


class NetworkSubmission(unittest.TestCase):
    def setUp(self):
        self.connect = self.enterContext(patch("socket.create_connection"))
        self.connection = self.connect.return_value

    def test_single_job(self):
        receipt = network.spool(ADDRESS, input=b"label")
        self.connect.assert_called_once_with((ADDRESS, 9100), timeout=5)
        self.connection.sendall.assert_called_once_with(b"label")
        self.connection.shutdown.assert_called_once_with(socket.SHUT_WR)
        self.assertIn(ADDRESS, receipt)

    def test_queue_streamed_over_one_connection(self):
        job = bytes(range(256)) * 513 + b"\x1a"
        network.spool(ADDRESS, stdin=io.BytesIO(job))
        self.connect.assert_called_once()
        chunks = [call.args[0] for call in self.connection.sendall.call_args_list]
        self.assertGreater(len(chunks), 1)
        self.assertEqual(b"".join(chunks), job)

    def test_connection_refused_before_submission(self):
        self.connect.side_effect = ConnectionRefusedError()
        with self.assertRaisesRegex(ValueError, "9100"):
            network.spool(ADDRESS, input=b"label")
        self.connection.sendall.assert_not_called()

    def test_interrupted_transfer_is_uncertain_and_never_retried(self):
        self.connection.sendall.side_effect = [None, BrokenPipeError()]
        with self.assertRaises(SubmissionUncertain):
            network.spool(ADDRESS, stdin=io.BytesIO(bytes(131072)))
        self.connect.assert_called_once()
        self.assertEqual(self.connection.sendall.call_count, 2)


class NetworkSettings(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = directory / "config" / "printer-host.txt"
        self.enterContext(patch.object(network, "HOST_FILE", self.path))
        self.enterContext(patch.dict(os.environ))
        os.environ.pop("PTOUCH_HOST", None)

    def test_host_validation(self):
        self.assertEqual(network.validate_host("  " + HOST + "  "), HOST)
        self.assertEqual(network.validate_host(ADDRESS), ADDRESS)
        for host in (
            "",
            "http://printer",
            "user@printer",
            "printer:9100",
            "bad..name",
            "0.0.0.0",
            "224.0.0.1",
            "255.255.255.255",
            "192.0.2.256",
        ):
            with self.subTest(host=host), self.assertRaises(ValueError):
                network.validate_host(host)

    def test_remember_override_and_clear(self):
        self.assertEqual(network.default_host(), "")
        network.remember(HOST)
        self.assertEqual(network.default_host(), HOST)
        with patch.dict(os.environ, PTOUCH_HOST=ADDRESS):
            self.assertEqual(network.default_host(), ADDRESS)
        self.path.write_text("invalid address")
        with self.assertRaises(ValueError):
            network.default_host()
        network.remember("")
        self.assertFalse(self.path.exists())
        self.assertEqual(network.default_host(), "")
