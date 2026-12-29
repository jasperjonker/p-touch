"""Preserve saved designs and drafts without persisting the print queue."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ptouch.library import Library
from ptouch.templates import simple_document


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.library = Library(self.folder)

    def test_legacy_design_and_preference_survive(self):
        label = simple_document("10 kΩ")
        label["items"][0].pop("fit")
        data = {"draft": label, "saved": [label], "quality": False}
        self.library.save(dict(data, queue=[simple_document("Private")]))
        self.assertEqual(Library(self.folder).data, data)

    def test_unreadable_library_cannot_be_overwritten(self):
        for damaged in ("{", "[]", '{"draft":{"items":null}}', '{"saved":[null]}'):
            with self.subTest(data=damaged):
                self.library.path.write_text(damaged)
                library = Library(self.folder)
                self.assertEqual(library.data, {})
                with self.assertRaisesRegex(ValueError, "Saving paused"):
                    library.save({"draft": simple_document()})
                self.assertEqual(self.library.path.read_text(), damaged)

    def test_failed_save_preserves_previous_file(self):
        previous = {"draft": simple_document("Old")}
        self.library.save(previous)
        with (
            patch.object(Path, "replace", side_effect=OSError("Disk full")),
            self.assertRaises(OSError),
        ):
            self.library.save({"draft": simple_document("New")})
        self.assertEqual(list(self.folder.iterdir()), [self.library.path])
        self.assertEqual(Library(self.folder).data, previous)
