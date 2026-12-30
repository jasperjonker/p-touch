import unittest
from unittest.mock import patch

from ptouch.numbering import Sequence
from ptouch.printer import DPM, FEED, spool, supports_high_res
from ptouch.usb_transport import Port
from tests.test_design import code, compose, document, raster, text

PORT = Port("TEST", "cups", "/fake/printer", "PT-P950NW")


def numbered(start="1", end=10, step=1, before="BBX-", after=""):
    return dict(
        text(before + start + after),
        numbering={"start": start, "end": end, "step": step, "before": before, "after": after},
    )


class TestSequence(unittest.TestCase):
    def test_batch(self):
        seq = Sequence(document(numbered()))
        data, length = seq.prepare(9, 1)
        longest = max(compose(document(text(f"BBX-{n}")), 9)[0].width for n in range(1, 11))
        with data:
            for n in range(1, 11):
                im, _ = compose(dict(document(text(f"BBX-{n}")), length=longest / DPM), 9)
                self.assertEqual(seq.render(n - 1, 9)[0].width, longest)
                single = raster(im, 9)
                prefix = data.read(202) if n == 1 else b""
                self.assertEqual(prefix, single[:202] if n == 1 else b"")
                packet = data.read(len(single) - 202)
                self.assertEqual(packet[:15], single[202:217])
                self.assertEqual(packet[15], 0 if n == 1 else 2 if n == 10 else 1)
                self.assertEqual(packet[16:-1], single[218:-1])
                self.assertEqual(packet[-1], 0x0C if n < 10 else 0x1A)
            self.assertEqual(data.read(), b"")
            self.assertEqual(longest * 10, length)

    def test_copies_and_spool(self):
        seq = Sequence(document(numbered(end=3, before="")))
        data, _ = seq.prepare(9, 2)
        with (
            data,
            patch("ptouch.printer.usb_device", return_value=PORT),
            patch("ptouch.printer.subprocess.run") as run,
        ):
            run.return_value.returncode = 0
            run.return_value.stdout = b"ok"
            self.assertEqual(spool(stdin=data), "ok")
            run.assert_called_once()
            self.assertEqual(run.call_args.kwargs["stdin"], data)
            self.assertEqual(run.call_args.args[0][6], "1")
            for idx, n in enumerate([1, 1, 2, 2, 3, 3]):
                im, _ = compose(document(text(str(n))), 9)
                target = raster(im, 9, first=idx == 0, last=idx == 5)
                self.assertEqual(data.read(len(target)), target)
            self.assertFalse(data.read())

    def test_linked_and_padded(self):
        for sym in ("qr", "code128"):
            original = document(
                dict(code(sym, ""), linked=True), numbered("001", 10, before="A2-", after="-B5")
            )
            seq = Sequence(original)
            self.assertEqual(seq.at(9)["items"][0]["value"], "A2-010-B5")
            self.assertEqual(seq.at(9)["items"][1]["value"], "A2-010-B5")
            self.assertEqual(original["items"][1]["value"], "A2-001-B5")
            for k in range(10):
                self.assertFalse(compose(seq.at(k), 9)[1]["error"])

    def test_descending(self):
        seq = Sequence(document(numbered("10", 2, 3)))
        self.assertEqual(list(seq.values), [10, 7, 4])
        self.assertEqual(seq.value(2), "BBX-4")

    def test_invalid_late_page(self):
        doc = document(numbered())
        series = Sequence(doc)
        widest = max(compose(series.at(i), 9)[0].width for i in range(9))
        doc["length"] = widest * 25.4 / 360
        with self.assertRaisesRegex(ValueError, "Number 10"):
            Sequence(doc).prepare(9, 1)

    def test_invalid_ranges(self):
        for params in [{"step": 0}, {"end": 501}, {"start": "-1"}]:
            with self.assertRaises(ValueError):
                Sequence(document(numbered(**params)))
        with self.assertRaises(ValueError):
            Sequence(document(numbered(end=100))).prepare(9, 6)

    def test_alignment_follows_number_and_tape(self):
        for layout in ("free", "row"):
            for h, fx in (("start", 0), ("center", 0.5), ("end", 1)):
                for v, fy in (("start", 0), ("center", 0.5), ("end", 1)):
                    item = dict(numbered(), x=6, y=12, pinX=h, pinY=v, vertical=v)
                    doc = dict(document(item), layout=layout, length=42, align=h, border=True)
                    seq = Sequence(doc)
                    for index, width in ((0, 9), (9, 9), (9, 18)):
                        _, info = compose(seq.at(index), width)
                        self.assertFalse(info["error"])
                        b = info["boxes"][0]
                        self.assertAlmostEqual(
                            b["x"] - info["left"],
                            fx * (info["w"] - 2 * info["left"] - b["w"]),
                            delta=0.5,
                        )
                        self.assertAlmostEqual(
                            b["y"] - info["top"], fy * (info["room"] - b["h"]), delta=0.5
                        )

    def test_anchor_with_manual_y(self):
        doc = dict(document(dict(numbered(), pinX="center", y=1)), layout="free", length=42)
        from ptouch.design import dots

        for size in (8, 12, 15):
            doc["items"][0]["size"] = size
            _, info = compose(doc, 9)
            b = info["boxes"][0]
            self.assertAlmostEqual(b["x"] + b["w"] / 2, info["w"] / 2, delta=0.5)
            self.assertEqual(b["y"] - info["top"], dots(1))

    def test_widest_in_middle_and_fixed_length(self):
        for layout in ("row", "free"):
            item = dict(numbered("1", 9), pinX="center", pinY="center")
            seq = Sequence(dict(document(item), layout=layout, border=True))
            lengths = [compose(seq.at(i), 9)[0].width for i in range(9)]
            self.assertGreater(max(lengths), min(lengths))
            for i in range(9):
                im, info = seq.render(i, 9)
                b = info["boxes"][0]
                self.assertEqual(im.width, max(lengths))
                self.assertAlmostEqual(b["x"] + b["w"] / 2, im.width / 2, delta=0.5)
            fixed = Sequence(dict(seq.doc, length=55))
            self.assertEqual(fixed.render(0, 9)[0].width, round(55 * DPM))

    def test_resolution_eligibility(self):
        device = {"media": "Laminated", "ink": "Black", "power": "AC power", "error": ""}
        self.assertTrue(supports_high_res(device))
        for change in (
            {"power": "Full battery"},
            {"ink": "White"},
            {"media": "Flexible ID"},
            {"error": "No tape"},
        ):
            self.assertFalse(supports_high_res(dict(device, **change)))

    def test_high_resolution_batch(self):
        seq = Sequence(document(dict(code("qr", ""), linked=True), numbered()))
        standard, normal_info = seq.render(0, 9)
        fine, fine_info = seq.render(0, 9, True)
        self.assertEqual(normal_info, fine_info)
        self.assertEqual(fine.width, standard.width * 2)
        self.assertNotEqual(fine.tobytes(), standard.resize(fine.size).tobytes())
        data, total = seq.prepare(9, 1, high_res=True)
        self.assertEqual(total, standard.width * 10)
        with data:
            self.assertEqual(data.read(202), bytes(200) + b"\x1b@")
            for i in range(10):
                header = data.read(36)
                self.assertEqual(header[7:11], bytes([6, 9, 9, 0]))
                self.assertIn(b"\x1biK\x48", header)
                self.assertIn(b"\x1bid\x38\x00", header)
                lines = int.from_bytes(header[11:15], "little")
                self.assertEqual(lines, 2 * (standard.width - 2 * FEED))
                data.seek(lines * 73, 1)
                self.assertEqual(data.read(1), b"\x1a" if i == 9 else b"\x0c")
            self.assertFalse(data.read())
