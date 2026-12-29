"""Check physical label geometry and linked template content without a printer."""

import unittest

from ptouch.design import compose, dots, measure, tile_for
from ptouch.media import DPM
from ptouch.numbering import Sequence
from ptouch.templates import simple_document

WRAP = {"kind": "wrap", "diameter": 6, "overlap": 5, "repeat": True}
FLAG = {"kind": "flag", "diameter": 6, "face": 20}
PANEL = {"kind": "panel", "count": 4, "pitch": 12}


def template(options, value="A1", length=0):
    return dict(simple_document(value, length), template=options)


class PhysicalTemplates(unittest.TestCase):
    def test_wrap_length_rotation_and_overlap(self):
        doc = template(WRAP)
        layout = measure(doc, 9)
        self.assertEqual(layout.length, dots(24))
        self.assertGreater(len(layout.placements), 1)
        image, info = compose(doc, 9)
        self.assertFalse(info["error"] or info["warning"])
        self.assertEqual(len(info["boxes"]), 1)
        self.assertEqual(image.crop((0, 0, dots(5), image.height)).getextrema(), (255, 255))
        for part in layout.placements:
            self.assertEqual(part.item["rotation"], 270)
            self.assertEqual(part.item["value"], "A1")
        self.assertEqual(doc["items"][0]["rotation"], 0)

    def test_wrap_manual_override_and_warning(self):
        doc = template(dict(WRAP, repeat=False), length=20)
        self.assertEqual(len(measure(doc, 9).placements), 1)
        image, info = compose(doc, 9)
        self.assertFalse(info["error"])
        self.assertIn("24 mm", info["warning"])
        self.assertEqual(image.width, dots(20))
        doc["length"] = 36
        self.assertFalse(compose(doc, 9)[1]["warning"])

    def test_flag_has_identical_faces_and_a_blank_band(self):
        doc = template(FLAG, "CAN-H")
        first, second = measure(doc, 9).placements
        image, info = compose(doc, 9)
        self.assertFalse(info["error"])
        self.assertEqual(image.width, dots(59))
        self.assertEqual(first.x, image.width - second.x - second.tile.width)
        self.assertEqual(first.tile.tobytes(), second.tile.tobytes())
        band = image.crop((dots(20), 0, image.width - dots(20), image.height))
        self.assertEqual(band.getextrema(), (255, 255))

    def test_repeats_follow_numbering(self):
        for options in (WRAP, FLAG):
            with self.subTest(options=options):
                doc = template(options)
                doc["items"][0]["numbering"] = {
                    "before": "A",
                    "after": "",
                    "start": "1",
                    "end": 9,
                    "step": 1,
                }
                changed = Sequence(doc).at(4)
                parts = measure(changed, 9).placements
                self.assertGreater(len(parts), 1)
                self.assertTrue(all(part.item["value"] == "A5" for part in parts))
                self.assertEqual(doc["items"][0]["value"], "A1")

    def test_panel_pitch_and_padding(self):
        doc = template(dict(PANEL, pitch=15.4), "P-098")
        layout = measure(doc, 12)
        self.assertEqual(layout.length, dots(61.6))
        self.assertEqual(
            [p.item["value"] for p in layout.placements], ["P-098", "P-099", "P-100", "P-101"]
        )
        self.assertEqual(len({p.size for p in layout.placements}), 1)
        for index, part in enumerate(layout.placements):
            expected = (index + 0.5) * 15.4 * DPM
            self.assertAlmostEqual(part.x + part.tile.width / 2, expected, delta=0.5)

    def test_resolution_preserves_layout(self):
        for options in (WRAP, FLAG, PANEL):
            with self.subTest(options=options):
                doc = template(options)
                normal, info = compose(doc, 9)
                high, fine_info = compose(doc, 9, high_res=True)
                self.assertFalse(info["error"])
                self.assertEqual(info, fine_info)
                self.assertEqual(high.size, (normal.width * 2, normal.height))

    def test_rejects_invalid_dimensions_or_missing_port_number(self):
        cases = [
            template(dict(WRAP, diameter=2)),
            template(dict(WRAP, diameter=150, overlap=90)),
            template(dict(WRAP, overlap=0)),
            template(dict(FLAG, face=0)),
            template(dict(PANEL, count=0)),
            template(dict(PANEL, count=96)),
            template(PANEL, "Switch"),
        ]
        for doc in cases:
            with self.subTest(doc=doc), self.assertRaises(ValueError):
                compose(doc, 9)

    def test_manual_text_size(self):
        doc = template(FLAG)
        doc["items"][0].update(fit=False, size=10)
        self.assertIsNone(measure(doc, 9).placements[0].size)
        doc["items"][0]["size"] = 70
        with self.assertRaisesRegex(ValueError, "font size"):
            compose(doc, 9)


class Equipment(unittest.TestCase):
    def test_qr_follows_serial_after_reordering_and_numbering(self):
        doc = simple_document("Pump A")
        name = doc["items"][0]
        serial = dict(name, value="SN-0042", role="serial")
        qr = {
            "kind": "qr",
            "role": "serialQR",
            "linked": True,
            "value": "stale",
            "size": 7,
            "vertical": "center",
        }
        doc["items"] = [name, qr, serial]
        serial["numbering"] = {"before": "SN-", "after": "", "start": "0042", "end": 50, "step": 1}
        for current, value in [(doc, "SN-0042"), (Sequence(doc).at(3), "SN-0045")]:
            with self.subTest(value=value):
                code = measure(current, 9).placements[1]
                expected = tile_for(dict(qr, value=value))
                self.assertEqual(code.tile.tobytes(), expected.tobytes())
        self.assertEqual(qr["value"], "stale")

    def test_missing_serial_does_not_print_a_stale_code(self):
        doc = simple_document("Pump A")
        doc["items"].append({"kind": "qr", "role": "serialQR", "linked": True, "value": "stale"})
        with self.assertRaisesRegex(ValueError, "source"):
            compose(doc, 9)
