"""Exercise portable files, library migration and non-destructive spreadsheet refresh."""

import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from openpyxl import Workbook
from PIL import Image

from ptouch.design import compose, png
from ptouch.library import Library
from ptouch.project import load_project, save_png, save_project
from ptouch.tabular import delimited, propose_refresh, read_table
from ptouch.templates import simple_document


class Projects(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.folder / "Pump.ptouch"
        self.doc = dict(simple_document("0042"), tapeWidth=24, copies=2, quality=True, page=0)
        self.doc["items"].append(
            {
                "kind": "image",
                "data": png(Image.new("L", (4, 5), 0)),
                "size": 5,
                "threshold": 128,
                "vertical": "center",
            }
        )

    def test_even_offline_an_embedded_logo_and_zeroes_survive(self):
        original, before = compose(self.doc, 24)
        save_project(
            self.path, dict(self.doc, host="10.2.3.4", queue=[1], device={"serial": "local"})
        )
        reopened = load_project(self.path)
        self.assertEqual((reopened["tapeWidth"], reopened["copies"]), (24, 2))
        self.assertEqual(reopened["items"][0]["value"], "0042")
        self.assertTrue({"queue", "host", "device"}.isdisjoint(reopened))
        image, after = compose(reopened, 24)
        self.assertEqual(before, after)
        self.assertEqual(image.tobytes(), original.tobytes())
        save_project(self.path, reopened)
        self.assertEqual(load_project(self.path), reopened)

    def test_preview_export_does_not_overwrite_a_label_or_leave_partial_bytes(self):
        source = self.folder / "original.lbx"
        source.write_bytes(b"original")
        image, _ = compose(self.doc, 24)
        with self.assertRaisesRegex(ValueError, "png"):
            save_png(source, image)
        self.assertEqual(source.read_bytes(), b"original")
        target = self.folder / "asset.PNG"
        save_png(target, image)
        original = target.read_bytes()
        with (
            patch.object(Path, "replace", side_effect=OSError("disk full")),
            self.assertRaises(OSError),
        ):
            save_png(target, image)
        self.assertEqual(target.read_bytes(), original)
        self.assertEqual(set(self.folder.iterdir()), {source, target})

    def test_atomic_failure_does_not_truncate(self):
        save_project(self.path, self.doc)
        before = self.path.read_bytes()
        with (
            patch.object(Path, "replace", side_effect=OSError("disk full")),
            self.assertRaises(OSError),
        ):
            save_project(self.path, dict(self.doc, name="new"))
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.folder.iterdir()), [self.path])

    def test_rejects_damaged_or_future_format_and_invalid_geometry(self):
        for invalid in (
            "[]",
            "{",
            '{"format":"ptouch-labels","version":2}',
            '{"format":"ptouch-labels","version":1}',
        ):
            self.path.write_text(invalid)
            with self.assertRaises(ValueError):
                load_project(self.path)
            self.assertEqual(self.path.read_text(), invalid)
        for change in (
            {"length": float("nan")},
            {"margin": -1},
            {"layout": "invalid"},
            {"tapeWidth": 45},
        ):
            with self.assertRaises(ValueError):
                save_project(self.path, dict(self.doc, **change))

    def test_project_validation_blocks_damaged_assets_and_incoherent_properties(self):
        for item in (
            {"kind": "image", "size": 12, "threshold": 150, "data": "YWJj"},
            {"kind": "box", "size": 44, "height": 24},
            {"kind": "barcode", "value": "123", "height": 10, "module": 2, "format": "qr"},
            {"kind": "text", "size": 12, "value": "A", "fieldHint": 5},
            {"kind": "text", "size": 12, "value": "A", "allowBlank": "true"},
            {"kind": "text", "size": 12, "value": "A", "numbering": {}},
            {
                "kind": "text",
                "size": 12,
                "value": "1",
                "numbering": {"before": "", "after": "", "start": "1", "end": 501, "step": 1},
            },
            {"kind": "text", "size": 12, "value": "A", "linked": True, "id": "x", "sourceId": "x"},
        ):
            with self.subTest(item=item), self.assertRaises(ValueError):
                save_project(self.path, dict(self.doc, items=[item]))
        self.assertFalse(self.path.exists())

    def test_broken_desktop_or_legacy_design_blocks_saved_library_replacement(self):
        for filename in ("library.json", "library-v2.json"):
            path = self.folder / filename
            original = json.dumps({"saved": [dict(self.doc, items=[{"kind": "unknown"}])]})
            path.write_text(original)
            desktop = Library(self.folder, desktop=True)
            self.assertIn("Saving paused", desktop.error)
            with self.assertRaises(ValueError):
                desktop.save({"saved": []})
            self.assertEqual(path.read_text(), original)

    def test_invalid_draft_cannot_make_saved_designs_unreadable(self):
        desktop = Library(self.folder, desktop=True)
        desktop.save({"saved": [self.doc], "draft": self.doc})
        before = desktop.path.read_bytes()
        for key in ("draft", "paused", "saved"):
            broken = dict(self.doc, tapeWidth=45)
            with self.assertRaises(ValueError):
                desktop.save({key: [broken] if key == "saved" else broken})
            self.assertEqual(desktop.path.read_bytes(), before)
        recovered = Library(self.folder, desktop=True)
        self.assertIsNone(recovered.error)
        self.assertEqual(recovered.data["saved"][0]["items"][0]["value"], "0042")
        desktop.save({"saved": [self.doc], "draft": simple_document("Fixed")})
        self.assertEqual(
            Library(self.folder, desktop=True).data["draft"]["items"][0]["value"], "Fixed"
        )

    def test_two_desktop_windows_cannot_overwrite_each_others_work(self):
        first = Library(self.folder, desktop=True)
        second = Library(self.folder, desktop=True)
        first.save({"draft": self.doc})
        with self.assertRaisesRegex(ValueError, "Another window"):
            second.save({"draft": simple_document("New")})
        third = Library(self.folder, desktop=True)
        first.save({"draft": simple_document("Changed")})
        previous = first.path.read_bytes()
        with self.assertRaisesRegex(ValueError, "Save file"):
            third.save({"draft": simple_document("Another")})
        self.assertEqual(first.path.read_bytes(), previous)
        self.assertEqual(list(self.folder.iterdir()), [first.path])
        save_project(self.path, self.doc)
        self.assertEqual(load_project(self.path)["items"][0]["value"], "0042")

    def test_desktop_failed_replace_releases_lock_for_retry(self):
        desktop = Library(self.folder, desktop=True)
        desktop.save({"draft": simple_document("First")})
        previous = desktop.path.read_bytes()
        with (
            patch.object(Path, "replace", side_effect=OSError("Disk full")),
            self.assertRaises(OSError),
        ):
            desktop.save({"draft": self.doc})
        self.assertEqual(desktop.path.read_bytes(), previous)
        self.assertEqual(list(self.folder.iterdir()), [desktop.path])
        desktop.save({"draft": self.doc})
        self.assertEqual(Library(self.folder, desktop=True).data["draft"]["tapeWidth"], 24)

    def test_library_migrates_once_and_never_overwrites_original(self):
        legacy = Library(self.folder)
        legacy.save({"draft": self.doc, "saved": [self.doc]})
        previous = legacy.path.read_bytes()
        desktop = Library(self.folder, desktop=True)
        self.assertIsNone(desktop.error)
        self.assertNotEqual(desktop.path, legacy.path)
        self.assertIn("id", desktop.data["draft"]["items"][0])
        desktop.save({"draft": simple_document("Quick"), "paused": self.doc, "queue": [1]})
        self.assertEqual(legacy.path.read_bytes(), previous)
        reloaded = Library(self.folder, desktop=True)
        self.assertEqual(reloaded.data["draft"]["items"][0]["value"], "Quick")
        self.assertEqual(reloaded.data["paused"]["tapeWidth"], 24)
        self.assertNotIn("queue", json.loads(desktop.path.read_text()))


class Tables(unittest.TestCase):
    def test_csv_tsv_and_paste(self):
        table = delimited('\ufeffID;Name;Room\r\n0042;"Pump, A\n""Left""";\r\n0042;Pump B;2')
        self.assertEqual(table["rows"][0]["cells"], ["0042", 'Pump, A\n"Left"', ""])
        self.assertNotEqual(table["rows"][0]["id"], table["rows"][1]["id"])
        pasted = delimited("ID\tCode\n001\t=1+2\n\n003\tABC")
        self.assertEqual(pasted["rows"][0]["cells"], ["001", "=1+2"])
        self.assertEqual(pasted["rows"][1]["cells"], ["", ""])
        for invalid in (
            "",
            "Name\n",
            "ID,ID\n1,2",
            "A,\nA,B",
            'ID,Name\n1,"unclosed',
            "ID\nA\tB\n" * 2002,
        ):
            with self.assertRaises(ValueError):
                delimited(invalid)

    def test_sheet_choice_zero_format_and_no_formula_execution(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = folder / "Machines.xlsx"
        book = Workbook()
        sheet = book.active
        sheet.title = "Machines"
        sheet.append(["ID", "Name", "Count"])
        sheet.append([42, "Pump A", 2])
        sheet["A2"].number_format = "0000"
        formulas = book.create_sheet("Calculations")
        formulas.append(["Total"])
        formulas.append(["=1+2"])
        book.save(path)
        self.assertEqual(read_table(path), {"sheets": ["Machines", "Calculations"]})
        batch = read_table(path, "Machines")
        self.assertEqual(batch["rows"][0]["cells"], ["0042", "Pump A", "2"])
        with self.assertRaisesRegex(ValueError, "no saved formula"):
            read_table(path, "Calculations")

    def test_review_is_a_copy_and_stable_keys_follow_column_and_row_moves(self):
        old = delimited("ID,Name,Copies\n0042,Pump A,2\n0043,Desk,1\n0044,Spare,1")
        old.update(key=old["columns"][0]["id"], copiesField=old["columns"][2]["id"])
        old["rows"][1]["selected"] = False
        frozen = deepcopy(old)
        new = delimited("Name,Copies,ID\nDesk,1,0043\nPump B,1,0042\nNew,1,0045")
        review = propose_refresh(old, new)
        self.assertEqual(old, frozen)
        self.assertEqual(
            [r["kind"] for r in review["changes"]], ["moved", "edited", "added", "removed"]
        )
        proposal = review["batch"]
        self.assertEqual(proposal["columns"][1]["id"], old["copiesField"])
        self.assertEqual(proposal["rows"][1]["id"], old["rows"][0]["id"])
        self.assertEqual([r["selected"] for r in proposal["rows"]], [False, True, False])
        self.assertEqual(proposal["rows"][1]["cells"], ["Pump B", "1", "0042"])

    def test_duplicate_or_missing_keys_never_guess_the_selection(self):
        old = delimited("ID,Name\n0042,Pump A")
        old["key"] = old["columns"][0]["id"]
        for incoming in ("ID,Name\n0042,Pump B\n0042,Desk", "Name\nPump A", "ID,Name\n,Pump A"):
            review = propose_refresh(old, delimited(incoming))
            self.assertTrue(all(not r["selected"] for r in review["batch"]["rows"]))
            self.assertEqual(review["changes"][0]["kind"], "ambiguous")
