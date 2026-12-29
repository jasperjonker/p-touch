import unittest
from unittest.mock import patch

from PIL import Image, ImageOps

from ptouch.design import compose, dots, tile_for
from ptouch.fonts import MissingFont, font_for, font_path
from ptouch.printer import FEED, TAPE, decode, raster

CODES = {
    "qr": "BBX-1",
    "code39": "BBX-1",
    "code128": "BBX-1",
    "ean13": "4006381333931",
    "ean8": "96385074",
    "upca": "036000291452",
}


def document(*items):
    return {"items": list(items), "align": "center", "layout": "row", "length": 0}


def code(sym, value):
    return {
        "kind": "qr" if sym == "qr" else "barcode",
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


def unpack(image, width):
    job = raster(image, width)
    n = image.width - 2 * FEED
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
        (FEED, (paper - printable) // 2),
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

    def test_barcodes(self):
        for sym, value in CODES.items():
            im, info = compose(document(code(sym, value)), 9)
            self.assertFalse(info["error"])
            self.assertEqual(im.tobytes(), unpack(im, 9).tobytes())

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

    def test_fit(self):
        for width in TAPE:
            im, info = compose(document(dict(text("BBX-1\nBattery pack"), fit=True)), width)
            self.assertFalse(info["error"])
            self.assertGreater(info["boxes"][0]["size"], 0)
            self.assertEqual(im.tobytes(), unpack(im, width).tobytes())

    def test_code_overlap(self):
        doc = dict(document(text(), code("qr", "BBX-1")), layout="free")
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

    def test_pillow_fallback_without_fontconfig(self):
        with patch("ptouch.fonts.subprocess.check_output", side_effect=FileNotFoundError):
            self.assertTrue(font_path("Sans", True, False).endswith("LiberationSans-Bold.ttf"))

    def test_missing_font_error_survives_auto_fit(self):
        with (
            patch("ptouch.fonts.subprocess.check_output", return_value="/missing/font.ttf"),
            patch("ptouch.fonts.ImageFont.truetype", side_effect=OSError),
            self.assertRaisesRegex(MissingFont, "Install the Liberation fonts"),
        ):
            compose(document(dict(text(), fit=True)), 9)


if __name__ == "__main__":
    unittest.main()
