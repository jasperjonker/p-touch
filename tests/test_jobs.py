"""Check complete print jobs and device errors without accessing USB or CUPS."""

import io
import subprocess
import unittest
from unittest.mock import Mock, patch

from PIL import Image, ImageOps

from ptouch import printer
from ptouch.design import compose, measure
from ptouch.jobs import prepare_job, submit_confirmed
from ptouch.media import DPM, FEED
from ptouch.numbering import Records
from ptouch.raster import raster
from ptouch.resources import example
from ptouch.templates import simple_document
from ptouch.usb_transport import Port

PORT = Port("TEST", "cups", "/fake/printer", "PT-P950NW")
READY = {
    "width": 9,
    "ink": "Black",
    "tape": "White",
    "power": "AC power",
    "media": "Laminated",
    "error": "",
}


def entry(doc, copies=1, width=9):
    return {"doc": doc, "copies": copies, "width": width}


def numbered(end=10):
    doc = simple_document("A9")
    doc["items"][0]["numbering"] = {"before": "A", "start": "9", "after": "", "end": end, "step": 1}
    return doc


class Jobs(unittest.TestCase):
    def check_pages(self, stream, images, high_res):
        """One initialization, one cut per label, and a final feed only on the last page."""
        self.assertEqual(stream.read(202), bytes(200) + b"\x1b@")
        feed = FEED * (2 if high_res else 1)
        for index, image in enumerate(images):
            last = index == len(images) - 1
            header = stream.read(36)
            self.assertEqual(header[:7], b"\x1bia\x01\x1biz")
            self.assertEqual(header[7:11], bytes([6, 9, 9, 0] if high_res else [4, 0, 9, 0]))
            lines = int.from_bytes(header[11:15], "little")
            self.assertEqual(lines, image.width - 2 * feed)
            self.assertEqual(header[15], 2 if last else 0 if index == 0 else 1)
            self.assertEqual(header[17:25], b"\x1biM\x40\x1biA\x01")
            self.assertEqual(header[25:29], b"\x1biK" + (b"\x48" if high_res else b"\x08"))
            self.assertEqual(header[29:], b"\x1bid" + feed.to_bytes(2, "little") + b"M\x00")
            # Compare pixels against a separately rendered label in the desired order.
            expected = raster(image, 9, high_res=high_res)[238:-1]
            self.assertEqual(stream.read(73 * lines), expected)
            self.assertEqual(stream.read(1), b"\x1a" if last else b"\x0c")
        self.assertEqual(stream.read(), b"")

    def test_mixed_queue(self):
        first, second = simple_document("Start"), simple_document("Next")
        wrap = dict(
            simple_document("B1"),
            template={"kind": "wrap", "diameter": 6, "overlap": 5, "repeat": True},
        )
        flag = dict(simple_document("C1"), template={"kind": "flag", "diameter": 6, "face": 20})
        panel = dict(simple_document("01"), template={"kind": "panel", "pitch": 12, "count": 4})
        entries = [
            entry(first),
            entry(second, 2),
            entry(numbered(), 2),
            entry(wrap),
            entry(flag),
            entry(panel),
        ]
        numbers = [simple_document("A9"), simple_document("A10")]
        longest = max(measure(doc, 9).length for doc in numbers)
        for doc in numbers:
            doc["length"] = longest / DPM
        a9, a10 = numbers
        expected = [first, second, second, a9, a9, a10, a10, wrap, flag, panel]
        for high_res in (False, True):
            with self.subTest(high_res=high_res):
                job = prepare_job(entries, 9, high_res)
                with job.stream:
                    images = [compose(doc, 9, high_res=high_res)[0] for doc in expected]
                    self.assertEqual(job.count, len(images))
                    self.assertEqual(
                        job.length, sum(image.width for image in images) // (2 if high_res else 1)
                    )
                    self.check_pages(job.stream, images, high_res)

    def test_invalid_last_page_discards_partial_data(self):
        doc = numbered()
        doc["items"][0].update(fit=False, size=10)
        doc["length"] = measure(doc, 9).length / DPM
        output = io.BytesIO()
        with (
            patch("ptouch.jobs.TemporaryFile", return_value=output),
            self.assertRaisesRegex(ValueError, "Label group 2.*Number 10"),
        ):
            prepare_job([entry(simple_document()), entry(doc)], 9)
        self.assertTrue(output.closed)

    def test_limits_across_groups(self):
        full = entry(numbered(end=33), 20)  # 25 numbers × 20 copies
        job = prepare_job([full], 9)
        with job.stream:
            self.assertEqual(job.count, 500)
        one = entry(simple_document())
        for invalid in [[], [full, one], [one, dict(one, width=12)]]:
            with self.subTest(entries=invalid), self.assertRaises(ValueError):
                prepare_job(invalid, 9)
        for copies in (0, 21, True, 1.5):
            with self.subTest(copies=copies), self.assertRaisesRegex(ValueError, "copies"):
                prepare_job([dict(one, copies=copies)], 9)

    def test_review_reads_exact_queued_raster_for_each_layout_without_advancing_submission(self):
        cables, asset = example("cables"), example("equipment")
        asset["cut"] = {"mode": "full", "mirror": True}
        for high_res in (False, True):
            job = prepare_job([entry(cables), entry(asset)], 9, high_res=high_res)
            with job.stream:
                self.assertEqual([r.first for r in job.review], [0, 2, 4, 6, 7, 8])
                self.assertEqual(job.review[3].codes, ("SN-0042",))
                for i in (5, 0, 2, 3, 1, 4):
                    expected, _ = Records(cables if i < 3 else asset).render(i % 3, 9, high_res)
                    if i >= 3:
                        expected = ImageOps.mirror(expected)
                    self.assertEqual(job.artwork(i), expected)
                    self.assertEqual(job.stream.tell(), 0)
                self.assertEqual(job.stream.read(202), bytes(200) + b"\x1b@")

    def test_confirmation_rechecks_device(self):
        job = prepare_job([entry(simple_document())], 9, high_res=True)
        send = Mock(return_value="receipt")
        with job.stream:
            for change in [
                {"width": 12},
                {"ink": "White"},
                {"power": "Full battery"},
                {"error": "Cover open"},
            ]:
                with self.subTest(change=change), self.assertRaises(ValueError):
                    submit_confirmed(job, READY, Mock(return_value=dict(READY, **change)), send)
            for invalid in (dict(READY, error="Cover open"), dict(READY, width=12)):
                with self.subTest(unchanged=invalid), self.assertRaises(ValueError):
                    submit_confirmed(job, invalid, Mock(return_value=invalid), send)
            with self.assertRaises(OSError):
                submit_confirmed(job, READY, Mock(side_effect=OSError("disconnected")), send)
            send.assert_not_called()
            self.assertEqual(
                submit_confirmed(job, READY, Mock(return_value=READY.copy()), send), "receipt"
            )
            send.assert_called_once_with(stdin=job.stream)

    def test_cli_copies_use_one_raw_job(self):
        image = Image.new("1", (200, 128), 255)
        image.putpixel((100, 50), 0)
        with (
            patch.object(printer, "usb_device", return_value=PORT),
            patch("ptouch.printer.subprocess.run") as run,
        ):
            run.return_value = subprocess.CompletedProcess([], 0, b"receipt\n", b"")
            self.assertEqual(printer.submit(image, 9, 3), "receipt")
            run.assert_called_once()
            self.assertEqual(run.call_args.args[0][3:7], ["-o", "raw", "-n", "1"])
            self.check_pages(io.BytesIO(run.call_args.kwargs["input"]), [image] * 3, False)


class DeviceErrors(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(printer, "usb_device", return_value=PORT))
        self.run = self.enterContext(patch("ptouch.printer.subprocess.run"))
        self.open = self.enterContext(patch("ptouch.printer.open", create=True))

    def test_spool_rejected_or_unconfirmed(self):
        self.run.return_value = subprocess.CompletedProcess([], 1, b"", b"Unknown printer")
        with self.assertRaisesRegex(ValueError, "Unknown printer"):
            printer.spool(input=b"job")
        self.run.side_effect = [
            subprocess.CompletedProcess([], 0, b"", b""),
            subprocess.TimeoutExpired("lp", 60),
            subprocess.CompletedProcess([], -15, b"", b""),
        ]
        for _ in range(3):
            with self.assertRaises(printer.SubmissionUncertain):
                printer.spool(input=b"job")
        self.assertEqual(self.run.call_count, 4)  # Never retry automatically.

    def test_unavailable_or_busy_cups_leaves_usb_alone(self):
        for problem, message in [
            (FileNotFoundError(2, "Missing", "/usr/bin/lpstat"), "CUPS client"),
            (subprocess.TimeoutExpired("lpstat", 4), "did not respond"),
            (subprocess.CompletedProcess([], 1, b""), "Cannot read"),
            (subprocess.CompletedProcess([], 0, b"pending"), "queue to finish"),
        ]:
            self.run.side_effect = [problem]
            with self.subTest(problem=problem), self.assertRaisesRegex(ValueError, message):
                printer.status()
        self.open.assert_not_called()

    def test_usb_unavailable(self):
        self.run.return_value = subprocess.CompletedProcess([], 0, b"")
        for problem, message in [
            (PermissionError(), "USB access denied"),
            (FileNotFoundError(), "disconnected"),
        ]:
            self.open.side_effect = problem
            with self.subTest(problem=problem), self.assertRaisesRegex(ValueError, message):
                printer.status()

    def test_usb_no_reply(self):
        self.run.return_value = subprocess.CompletedProcess([], 0, b"")
        dev = self.open.return_value.__enter__.return_value
        dev.write.return_value = 3
        with (
            patch("ptouch.printer.select.select", return_value=([], [], [])),
            self.assertRaisesRegex(ValueError, "No USB reply"),
        ):
            printer.status()
        dev.write.assert_called_once_with(b"\x1biS")
