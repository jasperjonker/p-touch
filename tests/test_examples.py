"""End-to-end offline projects. No printer access, even with a saved network default."""

import base64
import io
import re
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

import zxingcpp
from PIL import Image

from ptouch import cli, network
from ptouch.design import dots
from ptouch.jobs import plan_part, prepare_job
from ptouch.numbering import Records
from ptouch.project import save_project
from ptouch.proof import save_proof, save_queue_proof
from ptouch.resources import EXAMPLES, example
from ptouch.templates import simple_document


class ExampleProjects(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.project = self.folder / "rack.ptouch"
        self.proof = self.folder / "rack.html"
        self.preview = self.folder / "rack.png"
        self.enterContext(redirect_stderr(io.StringIO()))
        for obj, name in (
            (network, "default_host"),
            (cli, "submit"),
            (cli, "detect"),
            (cli, "status"),
        ):
            self.enterContext(patch.object(obj, name, side_effect=AssertionError("Printer access")))

    def test_every_installed_example_opens_and_preview_matches_proof(self):
        for name in EXAMPLES:
            with self.subTest(example=name):
                design = example(name)
                width = design["tapeWidth"]
                part = plan_part({"width": width, "copies": design["copies"], "doc": design}, width)
                save_project(self.project, design)
                cli.main(["--open", str(self.project), "--proof", str(self.proof)])
                html = self.proof.read_text(encoding="utf-8")
                rasters = re.findall('src="data:image/png;base64,([^"]+)"', html)
                self.assertEqual(len(rasters), len(part.pages))
                for index, encoded in enumerate(rasters):
                    expected, info = part.series.render(index, width)
                    self.assertFalse(info["error"])
                    with Image.open(io.BytesIO(base64.b64decode(encoded))) as page:
                        self.assertEqual(page.tobytes(), expected.tobytes())
                        if name == "equipment":
                            self.assertEqual(page.width, dots(50))
                            self.assertEqual(info["boxes"][1]["size"], 9.5)
                            self.assertEqual(zxingcpp.read_barcode(page).text, "SN-0042")
                        elif name == "asset-tags":
                            self.assertEqual(page.size, (1020, 340))
                            self.assertEqual(
                                [(b["x"], b["w"]) for b in info["boxes"]],
                                [(43, 227), (313, (417, 418)[index]), (774, 203)],
                            )
                            self.assertEqual(zxingcpp.read_barcode(page).text, f"{index + 42:04d}")
                        elif name == "inventory":
                            self.assertEqual(zxingcpp.read_barcode(page).text, f"{index + 42:04d}")
                if name == "inventory":
                    self.assertIn("Encoded value · <code>0048</code>", html)
                if name == "cables":
                    self.assertIn("6 labels · 40.0 × 9 mm · 240.0 mm", html)
                    self.assertIn("265 mm", html)
                    self.assertEqual(html.count("Half cut · Full cut"), 3)
                elif name == "patch-panel":
                    self.assertIn("1 label · 77.0 × 9 mm", html)
        with self.assertRaises(ValueError):
            example("../other")

    def test_select_a_single_pair_from_an_offline_project(self):
        design = example("inventory")
        save_project(self.project, design)
        cli.main(["--open", str(self.project), "--page", "7", "--preview", str(self.preview)])
        with Image.open(self.preview) as output:
            self.assertEqual(zxingcpp.read_barcode(output).text, "0048")
            self.assertEqual(output.tobytes(), Records(design).render(6, 9)[0].tobytes())
        before = self.project.read_bytes()
        for args in (
            ["--print"],
            ["--test"],
            ["--preview", str(self.project)],
            ["--proof", str(self.project)],
            ["--preview", str(self.preview), "--page", "13"],
        ):
            with self.subTest(args=args), self.assertRaises(SystemExit):
                cli.main(["--open", str(self.project), *args])
        self.assertEqual(self.project.read_bytes(), before)

    def test_short_feed_warning_preserves_design_size_in_standalone_and_queue(self):
        for length in (20, 24, 27, 40):
            doc = dict(simple_document("A", length), tapeWidth=9, copies=1)
            for documents in ([doc], [example("equipment"), doc]):
                save_queue_proof(self.proof, documents)
                html = self.proof.read_text(encoding="utf-8")
                self.assertIn(f"{length}.0 × 9 mm", html)
                self.assertEqual("27 mm minimum feed" in html, length < 27)
                entries = [{"doc": d, "width": 9, "copies": 1} for d in documents]
                job = prepare_job(entries, 9)
                with job.stream:
                    self.assertEqual(
                        job.length, dots(length) + (3 * dots(50) if len(documents) > 1 else 0)
                    )
                    self.assertEqual(bool(job.feed_note), length < 27)

    def test_queue_proof_preserves_physical_order_and_does_not_double_the_feed(self):
        first, second = example("cables"), example("equipment")
        first["name"] = "A & B"
        second["name"] = "<Pump>"
        save_queue_proof(self.proof, [first, second])
        result = self.proof.read_text(encoding="utf-8")
        self.assertLess(result.index("1. A &amp; B"), result.index("2. &lt;Pump&gt;"))
        self.assertIn("9 labels · 9 mm tape · 390.1 mm", result)
        self.assertIn("415 mm for a fresh run", result)
        self.assertEqual(result.count("initial feed"), 1)
        self.assertEqual(result.count("Half cut · Full cut"), 3)
        self.assertIn("Labels 5–6", result)
        self.assertIn("Label 7</h2>", result)
        self.assertIn("Label 9</h2>", result)
        self.assertNotIn(r"\n", result)
        first["cut"]["mode"] = "chain"
        with self.assertRaisesRegex(ValueError, "last queued"):
            save_queue_proof(self.proof, [first, second])
        self.assertEqual(self.proof.read_text(encoding="utf-8"), result)

    def test_no_script_in_proof_and_atomic_failure(self):
        design = example("cables")
        design["name"] = "</h1><script>oops()</script>"
        save_proof(self.proof, design)
        html = self.proof.read_text(encoding="utf-8")
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        design["batch"]["rows"][-1]["cells"][0] = ""
        with self.assertRaisesRegex(ValueError, "Row 3"):
            save_proof(self.proof, design)
        self.assertEqual(self.proof.read_text(encoding="utf-8"), html)
        self.assertEqual(list(self.folder.iterdir()), [self.proof])
