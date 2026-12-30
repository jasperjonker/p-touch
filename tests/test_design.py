import unittest
from unittest.mock import patch

import zxingcpp
from PIL import Image, ImageOps

from ptouch.design import compose, dots, tile_for
from ptouch.fonts import MissingFont, font_for, font_path
from ptouch.printer import FEED, TAPE, decode, raster

MATRIX_CODES = {
    "qr": zxingcpp.QRCode,
    "microqr": zxingcpp.MicroQRCode,
    "rmqr": zxingcpp.RMQRCode,
    "datamatrix": zxingcpp.DataMatrix,
    "datamatrix-rect": zxingcpp.DataMatrix,
    "dmre": zxingcpp.DataMatrix,
    "aztec": zxingcpp.Aztec,
    "pdf417": zxingcpp.PDF417,
    "micropdf417": zxingcpp.MicroPDF417,
}
LINEAR_CODES = {
    "code39": (zxingcpp.Code39, "BBX-1"),
    "code93": (zxingcpp.Code93, "BBX-1"),
    "code128": (zxingcpp.Code128, "BBX-1"),
    "itf": (zxingcpp.ITF, "00123456"),
    "codabar": (zxingcpp.Codabar, "A1234B"),
    "ean13": (zxingcpp.EAN13, "4006381333931"),
    "ean8": (zxingcpp.EAN8, "96385074"),
    "upca": (zxingcpp.UPCA, "036000291452"),
}


def document(*items):
    return {"items": list(items), "align": "center", "layout": "row", "length": 0}


def code(sym, value):
    return {
        "kind": "qr" if sym in MATRIX_CODES else "barcode",
        "value": value,
        "vertical": "center",
        "size": 7.4,
        "height": 7.1,
        "format": sym,
        "module": 3,
        "caption": True,
    }


def text(value="BBX-1"):
    return {
        "kind": "text",
        "value": value,
        "vertical": "center",
        "font": "Sans",
        "bold": True,
        "size": 9,
    }


def unpack(image, width, high_res=False):
    job = raster(image, width, high_res=high_res)
    feed = FEED * (2 if high_res else 1)
    n = image.width - 2 * feed
    assert bool(job[230] & 0x40) is high_res
    assert int.from_bytes(job[234:236], "little") == feed
    assert job[211] == width and int.from_bytes(job[213:217], "little") == n
    assert job[-1] == 26
    rows = job[238:-1]
    assert len(rows) == 73 * n
    assert all(rows[i : i + 3] == b"GF\0" for i in range(0, len(rows), 73))
    bits = b"".join(rows[i + 3 : i + 73] for i in range(0, len(rows), 73))
    head = Image.frombytes("1", (560, n), bits)
    paper, printable, offset = TAPE[width]
    out = Image.new("1", image.size, 255)
    out.paste(
        ImageOps.invert(head.crop((offset, 0, offset + printable, n))).transpose(
            Image.Transpose.TRANSPOSE
        ),
        (feed, (paper - printable) // 2),
    )
    return out


class Tests(unittest.TestCase):
    def test_status(self):
        packet = bytearray.fromhex(
            "8020423070300400000009010000000000000000000000000608000000000000"
        )
        r = decode(packet)
        self.assertEqual(
            (r["ink"], r["tape"], r["width"], r["power"], r["error"]),
            ("Black", "Yellow", 9, "AC power", ""),
        )
        packet[9] = 16
        self.assertIn("Cover open", decode(packet)["error"])

    def test_roundtrip(self):
        for w in TAPE:
            for align in ("start", "center", "end"):
                im, info = compose(dict(document(text()), align=align, length=40, border=True), w)
                self.assertFalse(info["error"])
                self.assertEqual(im.tobytes(), unpack(im, w).tobytes())

    def test_editor_type_uses_the_printed_bounds_at_both_resolutions(self):
        for item in (dict(text("Café"), reverse=True, rotation=90), code("code128", "TAPE-009")):
            doc = dict(document(item), border=True)
            for high in (False, True):
                actual, info = compose(doc, 24, high_res=high)
                dots_image, screen_info = compose(doc, 24, high_res=high, screen=True)
                smooth = screen_info.pop("screen")
                self.assertEqual(screen_info, info)
                self.assertFalse(info["error"])
                self.assertEqual(dots_image.tobytes(), actual.tobytes())
                scale = smooth.width // info["w"]
                self.assertGreater(scale, 1)
                self.assertEqual(smooth.size, (info["w"] * scale, info["h"] * scale))
                self.assertGreater(len(smooth.getcolors()), 2)
                if item["kind"] == "barcode":
                    self.assertEqual(zxingcpp.read_barcode(smooth).text, item["value"])

    def test_editor_preserves_matrix_modules_and_caps_long_label_zoom(self):
        doc = document(text(), code("datamatrix", "BBX-1"))
        exact, info = compose(doc, 9, screen=True)
        smooth = info["screen"]
        box = info["boxes"][1]
        rect = box["x"], box["y"], box["x"] + box["w"], box["y"] + box["h"]
        scale = smooth.width // exact.width
        matrix = smooth.crop(tuple(n * scale for n in rect))
        self.assertEqual(
            matrix.tobytes(),
            exact.crop(rect).convert("L").resize(matrix.size, Image.Resampling.NEAREST).tobytes(),
        )
        _, long = compose(dict(doc, length=500), 36, screen=True)
        self.assertEqual(long["screen"].size, (long["w"], long["h"]))
        _, only_code = compose(document(code("qr", "A")), 9, screen=True)
        self.assertNotIn("screen", only_code)

    def test_screen_failure_never_changes_the_print_path(self):
        doc = document(text())
        expected, info = compose(doc, 9)
        with patch("ptouch.design._screen_tile", side_effect=ValueError("oversized outline")):
            result, fallback = compose(doc, 9, screen=True)
        self.assertEqual(fallback, info)
        self.assertEqual(result.tobytes(), expected.tobytes())

    def test_barcodes(self):
        matrices = {sym: (fmt, "BBX-1") for sym, fmt in MATRIX_CODES.items()}
        databar = {
            "databar-expanded": (zxingcpp.DataBarExp, "00012345678905"),
            "databar-stacked": (zxingcpp.DataBarExpStk, "00012345678905"),
        }
        for sym, (fmt, value) in (matrices | LINEAR_CODES | databar).items():
            item = code(sym, value)
            width = 9
            expected = value
            if sym in databar:
                width = 24
                item.update(height=18, captionSize=5)
                expected = "(01)" + value
            for high_res in (False, True):
                with self.subTest(sym=sym, high_res=high_res):
                    image, info = compose(document(item), width, high_res=high_res)
                    self.assertFalse(info["error"])
                    printed = unpack(image, width, high_res)
                    self.assertEqual(image.tobytes(), printed.tobytes())
                    if high_res:
                        # Feed-axis dots have half the physical pitch in 720 dpi mode.
                        printed = printed.resize(
                            (printed.width // 2, printed.height), Image.Resampling.NEAREST
                        )
                    scan = zxingcpp.read_barcode(printed, formats=fmt)
                    self.assertIsNotNone(scan)
                    self.assertEqual(scan.format, fmt)
                    # UPC-A is also readable as EAN-13 with a leading zero.
                    self.assertIn(scan.text, (value, "0" + value) if sym == "upca" else (expected,))

    def test_smallest_print_size_on_6mm_tape(self):
        for sym, value, side in (("qr", "PRN-001", 29), ("microqr", "12345", 15)):
            with self.subTest(sym=sym):
                item = dict(code(sym, value), size=4.5, smallest=True)
                image, info = compose(document(item), 6)
                self.assertFalse(info["error"])
                self.assertIn("hard to scan", info["warning"])
                self.assertEqual((info["boxes"][0]["w"], info["boxes"][0]["h"]), (side, side))
                self.assertEqual(zxingcpp.read_barcode(unpack(image, 6)).text, value)
                high_res, _ = compose(document(item), 6, high_res=True)
                self.assertEqual(high_res, image.resize(high_res.size, Image.Resampling.NEAREST))

        # A longer value must not silently shrink an existing design to one dot.
        with self.assertRaisesRegex(ValueError, "Smallest print size"):
            tile_for(dict(code("qr", "https://example.com/a"), size=4.5))

    def test_matrix_unicode(self):
        for sym in MATRIX_CODES:
            with self.subTest(sym=sym):
                value = "ABC-ÅÄÖ"
                im, info = compose(document(code(sym, value)), 9)
                self.assertFalse(info["error"])
                self.assertEqual(zxingcpp.read_barcode(im).text, value)

    def test_matrix_sizes(self):
        # The grid dimensions below include the clear border used for scanning.
        for sym, version, width, height in (
            ("qr", 2, 33, 33),
            ("microqr", 4, 21, 21),
            ("rmqr", 2, 63, 11),
            ("datamatrix", 3, 16, 16),
            ("datamatrix-rect", 26, 34, 10),
            ("dmre", 32, 66, 10),
            ("aztec", 8, 31, 31),
        ):
            with self.subTest(sym=sym):
                item = dict(code(sym, "BBX-1"), version=version, size=5)
                scale = dots(item["size"]) // height
                self.assertEqual(tile_for(item).size, (width * scale, height * scale))

    def test_legacy_qr_defaults_to_auto(self):
        item = code("qr", "BBX-1")
        expected = tile_for(dict(item, version=0))
        del item["format"]
        self.assertEqual(tile_for(item), expected)

    def test_free_and_overflow(self):
        item = dict(text(), x=2, y=1)
        doc = dict(document(item), layout="free", length=30)
        _, info = compose(doc, 9)
        self.assertEqual(info["boxes"][0]["x"], info["left"] + dots(2))
        item["y"] = 9
        self.assertTrue(compose(doc, 9)[1]["error"])

    def test_invalid(self):
        with self.assertRaises(ValueError):
            tile_for(code("ean13", "4006381333930"))
        with self.assertRaises(ValueError):
            tile_for(dict(code("qr", "BBX-1"), size=1))
        for sym, version in (("qr", 41), ("datamatrix", 25), ("datamatrix-rect", 1)):
            with self.subTest(sym=sym), self.assertRaises(ValueError):
                tile_for(dict(code(sym, "BBX-1"), version=version))
        with self.assertRaises(ValueError):
            tile_for(dict(code("datamatrix", "Too long for 10x10"), version=1))
        with self.assertRaises(ValueError):
            tile_for(code("itf", "12345"))

    def test_fit(self):
        for width in TAPE:
            im, info = compose(document(dict(text("BBX-1\nBattery pack"), fit=True)), width)
            self.assertFalse(info["error"])
            self.assertGreater(info["boxes"][0]["size"], 0)
            self.assertEqual(im.tobytes(), unpack(im, width).tobytes())

    def test_code_overlap(self):
        for sym in ("qr", "datamatrix-rect", "code93"):
            with self.subTest(sym=sym):
                doc = dict(document(text(), code(sym, "BBX-1")), layout="free")
                self.assertIn("scannable", compose(doc, 9)[1]["error"])


class Fonts(unittest.TestCase):
    def setUp(self):
        font_path.cache_clear()
        self.addCleanup(font_path.cache_clear)

    def test_liberation_families_and_styles(self):
        for family in ("Sans", "Serif", "Mono"):
            for bold in (True, False):
                for italic in (True, False):
                    with self.subTest(family=family, bold=bold, italic=italic):
                        face = font_for(
                            {"font": family, "bold": bold, "italic": italic, "size": 12}, 1
                        )
                        name, style = face.getname()
                        self.assertEqual(name, "Liberation " + family)
                        self.assertEqual("Bold" in style, bold)
                        self.assertEqual("Italic" in style, italic)

    def test_bundled_typeface_without_fontconfig(self):
        with patch(
            "subprocess.check_output", side_effect=AssertionError("Fonts must work offline")
        ):
            self.assertTrue(font_path("Sans", True, False).endswith("LiberationSans-Bold.ttf"))

    def test_unsupported_characters_do_not_silently_print_replacement_boxes(self):
        with self.assertRaisesRegex(MissingFont, "U\\+1F3C6"):
            compose(document(dict(text(), value="Workshop 🏆", fit=True)), 9)
        _, info = compose(document(dict(text(), value="µA · 10 kΩ", fit=True)), 9)
        self.assertFalse(info["error"])

    def test_missing_font_error_survives_auto_fit(self):
        with (
            patch("ptouch.fonts.ImageFont.truetype", side_effect=OSError),
            self.assertRaisesRegex(MissingFont, "Missing bundled font"),
        ):
            compose(document(dict(text(), fit=True)), 9)


if __name__ == "__main__":
    unittest.main()
