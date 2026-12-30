"""Small synthetic fixtures exercise document conversion without relying on third-party files."""

import io
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

import zxingcpp
from PIL import Image

from ptouch.brother import read_brother
from ptouch.design import compose, measure
from ptouch.jobs import prepare_job
from ptouch.project import load_project, save_project

PAPER = '<style:paper width="33.6pt" height="142pt" orientation="landscape" />'
TEXT = """<text:text>
<pt:objectStyle x="6pt" y="5pt" width="45pt" height="16pt" angle="0">
<pt:expanded lock="0" linkID="1" linkStatus="PARENT" dbMergeFieldStyleName="ID"/>
</pt:objectStyle>
<text:ptFontInfo><text:logFont name="Arial" weight="700"/>
<text:fontExt size="10pt" underline="1"/></text:ptFontInfo>
<pt:data>0042</pt:data>
</text:text>"""
CODE = """<barcode:barcode>
<pt:objectStyle x="70pt" y="5pt" width="21pt" height="21pt">
<pt:expanded lock="2" linkID="1" linkStatus="CHILD"/></pt:objectStyle>
<barcode:barcodeStyle protocol="QRCODE"/>
<barcode:qrcodeStyle version="auto" eccLevel="15%"/>
<pt:data>0042</pt:data>
</barcode:barcode>"""
BITMAP = """<image:image><pt:objectStyle x="6pt" y="5pt" width="21pt" height="12pt" angle="90"/>
<image:imageStyle originalName="untrusted-source" fileName="Object0.bmp"/></image:image>"""


class BrotherFiles(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.folder / "Demo.lbx"

    def write(self, *contents, paper=PAPER):
        ns = " ".join(
            f'xmlns:{k}="http://schemas.brother.info/ptouch/2007/lbx/{k}"'
            for k in ("pt", "style", "text", "image", "barcode")
        )
        sheets = "".join(
            f'<style:sheet name="Test">{paper}<pt:objects>{body}</pt:objects></style:sheet>'
            for body in contents
        )
        label = f'<pt:document {ns} version="1.9"><pt:body>{sheets}</pt:body></pt:document>'
        with ZipFile(self.path, "w") as archive:
            archive.writestr("label.xml", label)
            image = io.BytesIO()
            Image.new("L", (10, 12), 0).save(image, "BMP")
            archive.writestr("Object0.bmp", image.getvalue())

    def test_linked_text_is_editable_and_print_needs_review(self):
        self.write(CODE + TEXT)
        original = self.path.read_bytes()
        doc = read_brother(self.path)
        self.assertEqual(doc["tapeWidth"], 12)
        self.assertTrue(any("Arial" in issue for issue in doc["review"]["issues"]))
        code, text = doc["items"]
        self.assertTrue(code["locked"] and text["bold"] and text["underline"])
        self.assertEqual(text["fieldHint"], "ID")
        self.assertEqual(code["sourceId"], text["id"])
        text["value"] = "0043"
        self.assertEqual(measure(doc, 12).placements[0].item["value"], "0043")
        entry = {"doc": doc, "width": 12, "copies": 1}
        with self.assertRaisesRegex(ValueError, "Review"):
            prepare_job([entry], 12)
        doc["review"]["accepted"] = True
        with prepare_job([entry], 12).stream as stream:
            self.assertTrue(stream.read(1))
        self.assertEqual(self.path.read_bytes(), original)

    def test_sheet_choice_bitmap_and_unsupported_object_report(self):
        self.write(
            TEXT,
            BITMAP
            + '<pt:symbol><pt:objectStyle x="10pt" y="1pt" width="5pt" height="5pt"/></pt:symbol>',
        )
        self.assertEqual(len(read_brother(self.path)["sheets"]), 2)
        doc = read_brother(self.path, 1)
        self.assertTrue(any("symbol" in issue for issue in doc["review"]["issues"]))
        self.assertEqual(doc["items"][0]["rotation"], 90)
        project = self.folder / "image.ptouch"
        save_project(project, doc)
        self.path.unlink()
        image, info = compose(load_project(project), 12)
        self.assertFalse(info["error"])
        self.assertEqual(image.getextrema(), (0, 255))

    def test_padding_is_explicit_and_follows_edits_and_check_digits(self):
        barcode = (
            CODE.replace(
                'protocol="QRCODE"',
                'protocol="EAN13" zeroFill="true" lengths="12" checkDigit="true" autoLengths="false" barWidth="0.8pt"',
            )
            .replace('width="21pt"', 'width="60pt"')
            .replace("0042", "12345678")
            .replace('linkStatus="CHILD"', 'linkStatus="NONE"')
        )
        self.write(barcode)
        doc = read_brother(self.path)
        item = doc["items"][0]
        self.assertTrue(item["zeroFill"])
        self.assertEqual(item["value"], "12345678")
        self.assertTrue(any("leading zeros" in issue for issue in doc["review"]["issues"]))
        image, info = compose(doc, 12)
        self.assertEqual(zxingcpp.read_barcode(image).text, "0000123456784")
        self.assertEqual(info["boxes"][0]["codeValue"], "0000123456784")
        item["value"] = "0000123456788"
        with self.assertRaisesRegex(ValueError, "check digit"):
            compose(doc, 12)

    def test_imported_databars_round_trip_with_gtin_check(self):
        for shape in ("RSSExpanded", "RSSExpandedStacked"):
            barcode = f"""<barcode:barcode>
            <pt:objectStyle x="6pt" y="5pt" width="100pt" height="51.2pt"/>
            <barcode:barcodeStyle protocol="RSS"/>
            <barcode:rssStyle model="{shape}" humanReadable="true" barWidth="0.1pt"/>
            <pt:data>00012345678905</pt:data></barcode:barcode>"""
            self.write(barcode, paper=PAPER.replace("33.6pt", "68pt"))
            doc = read_brother(self.path)
            image, info = compose(doc, 24)
            self.assertFalse(info["error"])
            self.assertEqual(zxingcpp.read_barcode(image).text, "(01)00012345678905")
            self.assertEqual(info["boxes"][0]["codeValue"], "(01)00012345678905")
            doc["items"][0]["value"] = "00012345678906"
            with self.assertRaisesRegex(ValueError, "check digit"):
                compose(doc, 24)

    def test_polygon_keeps_editable_geometry(self):
        self.write("""<pt:poly><pt:objectStyle x="8pt" y="6pt" width="20pt" height="12pt"/>
        <pt:polyStyle shape="POLYGON"><pt:polyOrgPos x="8pt" y="6pt" width="20pt" height="12pt"/>
        <pt:polyLinePoints points="10pt,7pt 27pt,7pt 18pt,17pt"/></pt:polyStyle></pt:poly>""")
        doc = read_brother(self.path)
        self.assertEqual(len(doc["items"][0]["points"]), 3)
        self.assertTrue(doc["items"][0]["closed"])
        closed, info = compose(doc, 12)
        self.assertFalse(info["error"])
        doc["items"][0]["closed"] = False
        self.assertNotEqual(compose(doc, 12)[0].tobytes(), closed.tobytes())

    def test_external_files_entities_and_unknown_media_are_not_accepted(self):
        self.write(BITMAP.replace("Object0.bmp", "../Object0.bmp"))
        with self.assertRaisesRegex(ValueError, "External"):
            read_brother(self.path)
        self.write(TEXT, paper=PAPER.replace("33.6pt", "175.7pt"))
        with self.assertRaisesRegex(ValueError, "media"):
            read_brother(self.path)
        with ZipFile(self.path, "w") as archive:
            archive.writestr("label.xml", '<!DOCTYPE test [<!ENTITY a "hello">]><test>&a;</test>')
        with self.assertRaises(ValueError):
            read_brother(self.path)
