"""Exercise CLI rendering and printing without opening GTK, USB or CUPS."""

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from ptouch import cli
from ptouch.design import compose, dots
from ptouch.templates import simple_document

READY = {"width": 9, "media": "Laminated", "ink": "Black", "power": "AC power", "error": ""}


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.status = self.enterContext(patch.object(cli, "status", return_value=READY))
        self.detect = self.enterContext(patch.object(cli, "detect", return_value=9))
        self.submit = self.enterContext(patch.object(cli, "submit", return_value="job 123"))
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.err = self.enterContext(redirect_stderr(io.StringIO()))

    def test_render_matches_editor(self):
        for text, width, length in [("BBX-1", 4, 0), ("A1\nPump", 9, 30), ("Battery", 18, 0)]:
            for high_res in (False, True):
                with self.subTest(text=text, high_res=high_res):
                    actual = cli.render(text, width, length, high_res=high_res)
                    expected, info = compose(
                        simple_document(text, length), width, high_res=high_res
                    )
                    self.assertFalse(info["error"])
                    self.assertEqual(actual.mode, "1")
                    self.assertEqual(actual.size, expected.size)
                    self.assertEqual(actual.tobytes(), expected.tobytes())

    def test_invalid_text_or_length(self):
        for value, length in [("", 0), ("a\nb\nc", 0), ("x" * 251, 0), ("id", 9), ("id", 501)]:
            with self.subTest(length=length, value=value), self.assertRaises(ValueError):
                cli.render(value, 9, length)

    def test_offline_preview(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "label.png"
            cli.main(["BBX-1", "--width", "9", "--preview", str(target)])
            with Image.open(target) as image:
                self.assertEqual(image.format, "PNG")
                self.assertEqual(round(image.info["dpi"][0]), 360)
                self.assertEqual(image.tobytes(), cli.render("BBX-1", 9).tobytes())
        self.status.assert_not_called()
        self.detect.assert_not_called()
        self.submit.assert_not_called()

    def test_quality_and_copies(self):
        cli.main(["BBX-1", "--print", "--width", "9", "--copies", "3"])
        self.status.assert_called_once_with()
        self.submit.assert_called_once()
        image, width, copies = self.submit.call_args.args
        self.assertEqual((width, copies), (9, 3))
        self.assertTrue(self.submit.call_args.kwargs["high_res"])
        self.assertEqual(image.tobytes(), cli.render("BBX-1", 9, high_res=True).tobytes())
        self.assertIn("720 dpi", self.err.getvalue())
        self.assertEqual(self.out.getvalue().strip(), "job 123")

    def test_falls_back_to_standard(self):
        for setting in [{"media": "Non-laminated"}, {"ink": "Red"}, {"power": "Full battery"}]:
            with self.subTest(setting=setting):
                self.status.return_value = dict(READY, **setting)
                cli.main(["BBX-1", "--print"])
                self.assertFalse(self.submit.call_args.kwargs["high_res"])
                image = self.submit.call_args.args[0]
                self.assertEqual(image.tobytes(), cli.render("BBX-1", 9).tobytes())

    def test_explicit_standard(self):
        cli.main(["BBX-1", "--print", "--standard", "--width", "9"])
        self.status.assert_called_once_with()
        self.detect.assert_not_called()
        self.assertEqual(self.submit.call_args.kwargs, {"high_res": False})
        cli.main(["BBX-1", "--print", "--standard"])
        self.assertEqual(self.status.call_count, 2)
        self.assertFalse(self.submit.call_args.kwargs["high_res"])

    def test_cannot_confirm_cassette(self):
        for result in [
            dict(READY, error="Cover open"),
            dict(READY, width=12),
            OSError("No USB reply"),
        ]:
            for flags in ([], ["--standard"]):
                with self.subTest(result=result, flags=flags), self.assertRaises(SystemExit):
                    self.status.side_effect = [result]
                    cli.main(["BBX-1", "--width", "9", "--print", *flags])
        self.submit.assert_not_called()

    def test_compact_diagnostic(self):
        cli.main(["--test"])
        self.status.assert_not_called()
        self.submit.assert_called_once()
        image, width = self.submit.call_args.args
        self.assertEqual((width, image.width), (4, dots(20)))
        self.assertEqual(self.submit.call_args.kwargs, {"check_width": False})
        self.assertEqual(image.tobytes(), cli.render("BBX-1", 4, 20).tobytes())
