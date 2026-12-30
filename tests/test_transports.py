"""Printer route and recovery tests. All connections are simulated."""

import io
import os
import sys
import unittest
from contextlib import nullcontext
from unittest.mock import Mock, patch

from ptouch import printer
from ptouch import usb_transport as usb
from ptouch.jobs import prepare_job, submit_confirmed
from ptouch.templates import simple_document
from tests.test_network import packet

FIRST = usb.Port("UNIT001", "cups", "/dev/usb/lp0", "Labels")
NEXT = usb.Port("UNIT002", "cups", "/dev/usb/lp1", "Cable")
MAC = usb.Port("UNIT003", "libusb")
WINDOWS = usb.Port("UNIT004", "usbprint", "simulated USBPRINT port")
DESTINATIONS = """
device for Labels: usb://Brother/PT-P950NW?serial=UNIT001
device for Cable: usb://Brother/PT-P950NW?serial=UNIT002
device for Office: socket://192.0.2.7:9100
device for Other: usb://Brother/PT-P900W?serial=UNIT001
"""


class USBTests(unittest.TestCase):
    @patch.dict(os.environ, {}, clear=True)
    def test_cups_resolution_uses_model_and_serial(self):
        self.assertEqual(usb.queue_for("UNIT001", DESTINATIONS, "Office"), "Labels")
        self.assertEqual(usb.queue_for("UNIT002", DESTINATIONS, "Labels"), "Cable")
        with self.assertRaisesRegex(ValueError, "matching"):
            usb.queue_for("UNIT003", DESTINATIONS, "Office")
        with patch.dict(os.environ, {"PTOUCH_QUEUE": "Office"}), self.assertRaises(ValueError):
            usb.queue_for("UNIT001", DESTINATIONS, "Office")

    def test_two_identical_units_require_a_choice_and_no_fallback(self):
        with (
            patch.object(usb, "ports", return_value=[FIRST, NEXT]),
            patch.object(usb, "cups_port", side_effect=lambda p, _: p),
        ):
            with self.assertRaisesRegex(ValueError, "serial"):
                usb.select_port(None, "Labels")
            self.assertEqual(usb.select_port("UNIT002", "Cable"), NEXT)
            with self.assertRaisesRegex(ValueError, "selected"):
                usb.select_port("UNIT003", "Labels")
        with (
            patch.object(printer, "usb_device", return_value=NEXT),
            patch.object(printer.subprocess, "run") as run,
        ):
            with self.assertRaisesRegex(ValueError, "queue changed"):
                printer.spool(serial="UNIT002", queue="Labels", input=b"test")
            run.assert_not_called()

    def test_filter_active_windows_printer_interfaces(self):
        path = r"\\?\usb#vid_04f9&pid_2086#unit004#{28d78fad-5a12-11d1-ae5b-0000f803a8c2}"
        paths = [path.replace("2086", "2085"), path, path.replace("04f9", "ffff")]
        self.assertEqual(list(usb.windows_ports(paths)), [usb.Port("UNIT004", "usbprint", path)])

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux USB file adapter")
    def test_linux_nonblocking_status_with_a_simulated_device(self):
        import pty
        import tty
        from concurrent.futures import ThreadPoolExecutor
        from select import select

        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        tty.setraw(slave)
        simulated = usb.Port("SIMULATED", "cups", os.ttyname(slave), "Simulated Labels")

        def reply():
            self.assertTrue(select([master], [], [], 4)[0])
            self.assertEqual(os.read(master, 32), b"\x1biS")
            # Ignore a previous completion event and wait for the requested status.
            os.write(master, packet(status=1).asOctets() + packet().asOctets())

        with (
            patch.object(printer, "usb_device", return_value=simulated),
            patch.object(
                printer.subprocess, "run", return_value=Mock(returncode=0, stdout=b"")
            ) as queue,
            ThreadPoolExecutor(max_workers=1) as worker,
        ):
            pending = worker.submit(reply)
            result = printer.status()
            pending.result()
        self.assertEqual(queue.call_args.args[0], ["/usr/bin/lpstat", "-o", simulated.queue])
        self.assertEqual((result["unit"], result["width"], result["error"]), ("SIMULATED", 9, ""))

    def test_split_usb_reply_and_ignoring_non_status_packets(self):
        for port in (MAC, WINDOWS):
            ready = packet().asOctets()
            read = Mock(side_effect=[packet(status=6).asOctets(), ready[:13], ready[13:]])
            write = Mock(return_value=3)
            with (
                patch.object(usb, "open_direct", return_value=nullcontext((read, write))),
                patch.object(printer, "usb_device", return_value=port),
            ):
                result = printer.status(port.serial)
            self.assertEqual((result["unit"], result["width"]), (port.serial, 9))
            write.assert_called_once_with(b"\x1biS", 3000)

    def test_transfer_receipt_and_no_retry_after_partial_write(self):
        for port in (MAC, WINDOWS):
            write = Mock(side_effect=lambda chunk, _timeout: len(chunk))
            data = b"sample" * 5000
            with patch.object(usb, "open_direct", return_value=nullcontext((None, write))):
                receipt = usb.direct_spool(port, stdin=io.BytesIO(data))
                self.assertIn("USB", receipt)
                self.assertEqual(b"".join(c.args[0] for c in write.call_args_list), data)
                write.reset_mock()
                write.side_effect = [16384, 22]
                with self.assertRaises(printer.SubmissionUncertain):
                    usb.direct_spool(port, stdin=io.BytesIO(data))
                self.assertEqual(write.call_count, 2)
        with (
            patch.object(usb, "open_direct", side_effect=PermissionError()),
            self.assertRaises(ValueError),
        ):
            usb.direct_spool(MAC, input=b"test")

    def test_change_of_unit_alone_prevents_submission(self):
        job = prepare_job([{"width": 9, "copies": 1, "doc": simple_document()}], 9)
        with job.stream:
            before = {"width": 9, "unit": FIRST.serial, "error": ""}
            after = dict(before, unit=NEXT.serial)
            send = Mock()
            with self.assertRaisesRegex(ValueError, "changed"):
                submit_confirmed(job, before, lambda: after, send)
            send.assert_not_called()

    def test_unflagged_error_reply_also_blocks_usb(self):
        read = Mock(return_value=packet(status=2).asOctets())
        with patch.object(usb, "open_direct", return_value=nullcontext((read, lambda *_: 3))):
            self.assertIn("reported an error", usb.direct_status(MAC)["error"])

    def test_claim_matching_libusb_interface_and_dispose(self):
        from usb import util

        class Interface(list):
            bInterfaceNumber = 0
            bInterfaceClass = 7

        inbound = Mock(bEndpointAddress=0x81, bmAttributes=2)
        outbound = Mock(bEndpointAddress=2, bmAttributes=2)
        inbound.read.return_value = packet().asOctets()
        outbound.write.return_value = 3
        interface = Interface([outbound, inbound])
        target = Mock(serial_number=MAC.serial)
        target.get_active_configuration.return_value = {(0, 0): interface}
        other = Mock(serial_number="OTHER")
        with (
            patch.object(usb, "_libusb_devices", return_value=[other, target]),
            patch.object(util, "claim_interface") as claim,
            patch.object(util, "dispose_resources") as dispose,
        ):
            self.assertEqual(usb.direct_status(MAC)["width"], 9)
            claim.assert_called_once_with(target, 0)
            outbound.write.assert_called_once_with(b"\x1biS", timeout=3000)
            other.get_active_configuration.assert_not_called()
            dispose.assert_called_once_with(target)
            interface.remove(inbound)
            with self.assertRaisesRegex(ValueError, "bidirectional"):
                usb.direct_status(MAC)
            self.assertEqual(dispose.call_count, 2)

    def test_windows_pending_io_keeps_events_and_buffers_alive_and_drains_cancel(self):
        class WindowsError(Exception):
            pass

        class Overlapped:
            @property
            def hEvent(self):
                return 42

            @hEvent.setter
            def hEvent(self, value):
                pass

        api = Mock()
        events = Mock(WAIT_OBJECT_0=0)
        events.WaitForSingleObject.return_value = 0
        constants = Mock(GENERIC_READ=1, GENERIC_WRITE=2, OPEN_EXISTING=3, FILE_FLAG_OVERLAPPED=4)
        modules = {
            "win32con": constants,
            "win32event": events,
            "win32file": api,
            "pywintypes": Mock(OVERLAPPED=Overlapped, error=WindowsError),
        }
        api.AllocateReadBuffer.side_effect = bytearray

        def read(handle, buffer, overlapped):
            self.assertEqual(len(buffer), 32)
            buffer[:] = packet().asOctets()
            return 997, buffer

        api.ReadFile.side_effect = read
        api.GetOverlappedResult.side_effect = [3, 32, WindowsError()]
        handle = api.CreateFile.return_value
        with patch.dict("sys.modules", modules):
            self.assertEqual(usb.direct_status(WINDOWS)["width"], 9)
            self.assertEqual(api.WriteFile.call_args.args[1], b"\x1biS")
            self.assertEqual(events.CreateEvent.return_value.Close.call_count, 2)
            handle.Close.assert_called_once()
            events.WaitForSingleObject.return_value = 258
            with self.assertRaisesRegex(ValueError, "did not respond"):
                usb.direct_status(WINDOWS)
            api.CancelIo.assert_called_once_with(handle)
            self.assertIs(api.GetOverlappedResult.call_args.args[2], True)
            self.assertEqual(handle.Close.call_count, 2)
            self.assertEqual(events.CreateEvent.return_value.Close.call_count, 3)
            api.CreateFile.side_effect = WindowsError("access denied")
            with self.assertRaisesRegex(ValueError, "access"):
                usb.direct_status(WINDOWS)
