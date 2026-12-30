"""Verify the installed entry points, resources and headless CLI."""

import subprocess
import sys
import tempfile
import unittest
from importlib.metadata import distribution
from pathlib import Path

from PIL import Image

from ptouch.cli import main
from ptouch.printer import TAPE
from ptouch.resources import editor_html


class PackageTests(unittest.TestCase):
    def test_console_commands(self):
        package = distribution("p-touch")
        commands = {
            entry.name: entry for entry in package.entry_points if entry.group == "console_scripts"
        }
        for name in ("ptouch", "p-touch"):
            self.assertIs(commands[name].load(), main)

    def test_editor_assets(self):
        html = editor_html()
        self.assertIn("P-touch Labels", html)
        self.assertIn("window.qt.webChannelTransport", html)
        self.assertNotIn("/*studio.", html)
        self.assertNotIn("<script src=", html)

    def test_module_preview_outside_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "ptouch",
                    "BBX-1",
                    "--width",
                    "9",
                    "--preview",
                    "sample.png",
                ],
                cwd=tmp,
                check=True,
            )
            with Image.open(Path(tmp) / "sample.png") as image:
                self.assertEqual(image.height, TAPE[9][0])
                self.assertEqual(image.getextrema(), (0, 255))
