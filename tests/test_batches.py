"""Simulate physical pages, avoiding a connection to any printer."""

import base64
import io
import unittest
from copy import deepcopy

import zxingcpp
from PIL import Image, ImageOps

from ptouch.design import compose, dots, measure
from ptouch.finishing import Finish, finishes
from ptouch.jobs import plan_part, prepare_job
from ptouch.numbering import Records
from ptouch.preview import Preview
from ptouch.raster import raster
from ptouch.tabular import delimited
from ptouch.templates import simple_document


def mapped(data="ID\tQty\nA\t2\nB\t2\nC\t2", length=40):
    doc = simple_document("Example", length)
    batch = doc["batch"] = delimited(data)
    doc["items"][0]["field"] = batch["columns"][0]["id"]
    batch["copiesField"] = batch["columns"][1]["id"]
    return doc


def entry(doc, **options):
    return {"doc": doc, "width": 9, "copies": 1, **options}


class Batches(unittest.TestCase):
    def test_mirrored_batch_screen_and_dot_view_follow_the_selected_record(self):
        doc = dict(mapped(), cut={"mirror": True})
        engine = Preview()
        events = []

        def run(advance):
            while advance():
                pass

        for page in (0, 2):
            req = entry(doc, page=page, id=page)
            engine.render(req, run, lambda _, data: events.append(data))
            event = events[-1]
            self.assertFalse(event["error"])
            with Image.open(io.BytesIO(base64.b64decode(event["png"]))) as mask:
                export = engine.export(req)
                self.assertEqual(mask.size, export.size)
                self.assertEqual(
                    mask.getchannel("A").tobytes(), ImageOps.invert(export.convert("L")).tobytes()
                )
            with Image.open(io.BytesIO(base64.b64decode(event["smooth"]))) as smooth:
                _, measured = engine.series.render(page, 9, screen=True)
                expected = ImageOps.invert(ImageOps.mirror(measured["screen"]))
                self.assertEqual(smooth.getchannel("A").tobytes(), expected.tobytes())
        self.assertNotEqual(events[0]["smooth"], events[1]["smooth"])

    def test_shorter_text_is_an_option_never_a_silent_change(self):
        def preview(design):
            events = []
            Preview().render(
                entry(design, id=1, copies=3),
                lambda advance: advance(),
                lambda name, result: events.append(result),
            )
            return events[-1]

        doc = simple_document("M3 washers")
        before = deepcopy(doc)
        full = preview(doc)
        self.assertEqual(doc, before)
        self.assertEqual((full["w"], full["plan"]["count"]), (780, 3))
        self.assertEqual(full["compact"], {"size": 12, "w": 418})
        doc["items"][0]["maxSize"] = full["compact"]["size"]
        compact = preview(doc)
        self.assertNotIn("compact", compact)
        self.assertEqual(compact["w"], full["compact"]["w"])
        job = prepare_job([entry(doc, copies=3)], 9, True)
        with job.stream:
            self.assertEqual(job.length, compact["w"] * 3)
        for field in ({"locked": True}, {"maxSize": 18}, {"fit": False}):
            doc = deepcopy(before)
            doc["items"][0].update(field)
            self.assertNotIn("compact", preview(doc))
        self.assertNotIn("compact", preview(dict(before, length=70)))
        doc = deepcopy(before)
        doc["items"][0]["minSize"] = 18
        self.assertEqual(preview(doc)["compact"]["size"], 18)
        self.assertNotIn("compact", preview(simple_document("Hi")))

    def test_six_in_order_and_one_half_cut_per_pair(self):
        doc = mapped()
        doc["cut"] = {"mode": "pair"}
        frozen = deepcopy(doc)
        series = Records(doc)
        job = prepare_job([entry(doc)], 9, media="Flexible ID")
        with job.stream:
            self.assertEqual((job.length, job.count), (6 * dots(40), 6))
            for i, value in enumerate("AABBCC"):
                self.assertEqual(series.at(i // 2)["items"][0]["value"], value)
                image, info = series.render(i // 2, 9)
                self.assertFalse(info["error"])
                cut = Finish("half" if not i % 2 else "full")
                packet = raster(image, 9, first=i == 0, last=i == 5, finish=cut)
                self.assertEqual(job.stream.read(len(packet)), packet)
                self.assertEqual(job.finishing[i], cut)
            self.assertFalse(job.stream.read())
        self.assertEqual(doc, frozen)

    def test_different_material_blocks_submission_but_preserves_the_offline_plan(self):
        for option, expected in (
            ({"material": "flexible"}, "Flexible ID"),
            ({"cut": {"mode": "pair"}}, "Half cuts"),
        ):
            doc = {**mapped(), **option}
            req = entry(doc, id=1, device={"media": "Non-laminated", "width": 9})
            events = []

            def run(advance):
                while advance():
                    pass

            Preview().render(req, run, lambda _name, info, events=events: events.append(info))
            self.assertEqual(events[-1]["plan"]["count"], 6)
            self.assertIn(expected, events[-1]["printBlocked"])
            with self.assertRaisesRegex(ValueError, expected):
                prepare_job([req], 9, media="Non-laminated")

    def test_test_print_and_reprint_use_same_resolved_layout_as_all(self):
        doc = mapped("ID,Qty\nPump a very long name,2\nB,3", length=0)
        doc["cut"] = {"mode": "chain"}
        series = Records(doc)
        expected, info = series.render(1, 9, True)
        for action, count in (("test", 1), ("reprint", 3)):
            job = prepare_job([entry(doc, page=1, action=action)], 9, True)
            with job.stream:
                self.assertEqual(job.length, count * info["w"])
                self.assertEqual(job.count, count)
                if count == 1:
                    self.assertEqual(job.stream.read(), raster(expected, 9, high_res=True))
        self.assertEqual([r["cells"][1] for r in doc["batch"]["rows"]], ["2", "3"])

    def test_fixed_batch_uses_one_size_per_field_and_reports_last_bad_row(self):
        doc = mapped("ID,Qty\nA,1\nABCD,1\nSome long words,1")
        series = Records(doc)
        self.assertEqual(len({series.render(i, 9)[1]["boxes"][0]["size"] for i in range(3)}), 1)
        doc["items"][0]["minSize"] = 18
        with self.assertRaisesRegex(ValueError, "Row 3.*fit"):
            prepare_job([entry(doc)], 9)
        doc["batch"]["rows"][2]["selected"] = False
        job = prepare_job([entry(doc)], 9)
        with job.stream:
            self.assertEqual(job.count, 2)

    def test_per_record_copies_and_selection_limits(self):
        for qty in ("0", "-1", "21", "", "1.0", "9x"):
            with self.assertRaisesRegex(ValueError, "Row 2.*copies"):
                prepare_job([entry(mapped(f"ID,Qty\nA,1\nB,{qty}"))], 9)
        doc = mapped("ID,Qty\n" + "A,20\n" * 25)
        self.assertEqual(plan_part(entry(doc), 9).count, 500)
        with self.assertRaisesRegex(ValueError, "500"):
            prepare_job([entry(doc), entry(simple_document())], 9)
        with self.assertRaisesRegex(ValueError, "20 copies"):
            prepare_job([entry(doc, copies=2)], 9)

    def test_multiple_fields_and_explicit_links_survive_layer_reordering(self):
        doc = mapped("Serial,Qty,Name\nSN-0042,2,PT-P950NW\nSN-0043,1,Backup", 50)
        serial = doc["items"][0]
        serial.update(id="serial", locked=True)
        name = dict(
            serial, id="name", locked=False, bold=False, field=doc["batch"]["columns"][2]["id"]
        )
        qr = {
            "kind": "qr",
            "size": 7.4,
            "linked": True,
            "sourceId": "serial",
            "locked": True,
            "vertical": "center",
        }
        doc["items"] = [name, qr, serial]
        for fine in (False, True):
            image, info = Records(doc).render(0, 9, fine)
            self.assertFalse(info["error"])
            self.assertEqual(info["w"], dots(50))
            if not fine:
                self.assertEqual(zxingcpp.read_barcode(image).text, "SN-0042")
            self.assertEqual(Records(doc).at(1)["items"][1]["value"], "SN-0043")
        doc["items"].pop()
        with self.assertRaisesRegex(ValueError, "source"):
            Records(doc).at(0)

    def test_locked_qr_and_serial_keep_coordinates_with_different_name_lengths(self):
        doc = mapped("Name,Qty\nPump A,1\nWater pump,1\nCooling pump,1", length=50)
        item = doc["items"][0]
        serial = dict(simple_document("SN-0042")["items"][0], id="serial", maxSize=10, locked=True)
        qr = {
            "kind": "qr",
            "size": 7.4,
            "sourceId": "serial",
            "linked": True,
            "locked": True,
            "vertical": "center",
        }
        doc["items"] = [serial, dict(item, bold=False, minSize=8), qr]
        series = Records(doc)
        boxes = []
        for index in range(3):
            image, info = series.render(index, 9)
            boxes.append(info["boxes"])
            self.assertEqual(zxingcpp.read_barcode(image).text, "SN-0042")
            self.assertGreaterEqual(boxes[-1][1]["size"], 8)
        for row in boxes[1:]:
            self.assertEqual(row[0], boxes[0][0])
            self.assertEqual(row[2], boxes[0][2])
            self.assertEqual(row[1]["size"], boxes[0][1]["size"])

    def test_widest_fields_in_different_rows_fit_in_fixed_columns(self):
        from ptouch.resources import example

        doc = example("inventory")
        doc["batch"]["rows"] = doc["batch"]["rows"][:2]
        doc["batch"]["rows"][0]["cells"] = ["SN-0042999", "A", "1"]
        doc["batch"]["rows"][1]["cells"] = ["1", "Cooling pump", "1"]
        series = Records(doc)
        layouts = [series.render(i, 9) for i in (0, 1)]
        for i, (image, info) in enumerate(layouts):
            self.assertFalse(info["error"])
            self.assertGreaterEqual(info["boxes"][1]["size"], 8)
            self.assertEqual(zxingcpp.read_barcode(image).text, doc["batch"]["rows"][i]["cells"][0])
        for key in ("x", "y", "w", "h"):
            self.assertEqual(layouts[0][1]["boxes"][-1][key], layouts[1][1]["boxes"][-1][key])
        doc["items"][0]["minSize"] = 10
        with self.assertRaisesRegex(ValueError, "Row 2.*locked"):
            Records(doc).render(0, 9)

    def test_slot_layouts_preserve_blank_positions_and_count_strips(self):
        for kind in ("panel", "punchdown", "faceplate"):
            doc = mapped("ID,Qty\nNAS,1\nAP-01,1\n,1\nCAM-03,1\nRouter,1", length=0)
            doc["template"] = {"kind": kind, "pitch": 15.4, "count": 5}
            group = plan_part(entry(doc), 9)
            self.assertEqual(group.count, 1)
            layout = measure(group.series.at(0), 9)
            self.assertEqual(layout.length, dots(77))
            for slot, part in zip([0, 1, 3, 4], layout.placements, strict=True):
                self.assertAlmostEqual(
                    part.x + part.tile.width / 2, dots((slot + 0.5) * 15.4), delta=1
                )

    def test_autofit_reserves_a_pinned_code_and_minimum_type_size(self):
        doc = simple_document("Pump A · SN-0042", 50)
        doc["layout"] = "free"
        doc["items"][0].update(pinY="center", minSize=6)
        doc["items"].append(
            {
                "kind": "qr",
                "size": 7.4,
                "value": "SN-0042",
                "locked": True,
                "pinX": "end",
                "pinY": "center",
            }
        )
        image, info = compose(doc, 9)
        self.assertFalse(info["error"])
        first, last = info["boxes"]
        self.assertLessEqual(first["x"] + first["w"] + dots(1), last["x"])
        self.assertEqual(zxingcpp.read_barcode(image).text, "SN-0042")

    def test_fit_sees_later_locked_automatic_text(self):
        doc = simple_document("A long name beside an ID", 50)
        doc["layout"] = "free"
        doc["items"][0].update(pinY="center")
        doc["items"].append(
            dict(
                simple_document("0042")["items"][0],
                locked=True,
                pinX="end",
                pinY="center",
                maxSize=10,
            )
        )
        for items in (doc["items"], doc["items"][::-1]):
            layout = measure(dict(doc, items=items), 9)
            left, right = sorted(layout.placements, key=lambda part: part.x)
            self.assertLessEqual(left.x + left.tile.width + dots(1), right.x)

    def test_auto_length_leaves_room_for_end_and_center_pinned_qr(self):
        for pin in ("center", "end"):
            doc = dict(simple_document("Pump A"), layout="free")
            doc["items"][0].update(pinY="center", minSize=7)
            doc["items"].append(
                {
                    "kind": "qr",
                    "size": 7.4,
                    "value": "SN-0042",
                    "locked": True,
                    "pinX": pin,
                    "pinY": "center",
                }
            )
            image, info = compose(doc, 9)
            self.assertFalse(info["error"])
            text, code = info["boxes"]
            self.assertEqual(text["x"] + text["w"] + dots(1), code["x"])
            self.assertEqual(zxingcpp.read_barcode(image).text, "SN-0042")
            self.assertEqual(compose(doc, 9, high_res=True)[1], info)

    def test_free_fit_can_use_space_above_a_locked_object(self):
        doc = dict(simple_document("First line", 44), layout="free")
        doc["items"][0].update(pinX="center", pinY="start", minSize=6)
        doc["items"].append(
            dict(
                simple_document("SERIAL-42")["items"][0],
                locked=True,
                fit=False,
                pinX="center",
                pinY="end",
                size=9,
            )
        )
        _, info = compose(doc, 12)
        self.assertFalse(info["error"])
        upper, lower = info["boxes"]
        self.assertLessEqual(upper["y"] + upper["h"] + dots(1), lower["y"])
        self.assertGreaterEqual(upper["size"], 6)

    def test_conflicting_locked_serial_is_editable_and_never_printable(self):
        doc = dict(simple_document("Name", 50), layout="free")
        doc["items"][0].update(x=7, pinY="center", minSize=7)
        doc["items"].append(
            dict(
                simple_document("SERIAL-42")["items"][0],
                locked=True,
                fit=False,
                x=6,
                pinY="center",
                size=9,
            )
        )
        before = deepcopy(doc)
        preview = Preview()
        callbacks, events = [], []
        request = entry(doc, id=1)
        preview.render(request, callbacks.append, lambda _, info: events.append(info))
        self.assertFalse(callbacks[0]())
        info = events[0]
        self.assertIn("locked", info["error"])
        self.assertNotIn("plan", info)
        self.assertEqual(info["problemObject"], 0)
        self.assertTrue(info["boxes"][0]["outside"] and info["png"])
        with self.assertRaisesRegex(ValueError, "locked"):
            preview.export(request)
        with self.assertRaisesRegex(ValueError, "locked"):
            prepare_job([entry(doc)], 9)
        self.assertEqual(doc, before)
        doc["items"][0]["x"] = 27
        self.assertFalse(compose(doc, 9)[1]["error"])

    def test_free_batch_expands_for_longest_value_beside_locked_code(self):
        doc = dict(mapped("ID,Qty\nR,2\nPump house,1", 0), layout="free")
        doc["items"][0].update(pinY="center", maxSize=12)
        doc["items"].append(
            {
                "kind": "qr",
                "size": 7.4,
                "value": "SN-0042",
                "locked": True,
                "pinX": "end",
                "pinY": "center",
            }
        )
        series = Records(doc)
        locations = []
        for index in range(2):
            image, info = series.render(index, 9)
            first, last = info["boxes"]
            self.assertFalse(info["error"])
            self.assertLessEqual(first["x"] + first["w"] + dots(1), last["x"])
            self.assertEqual(zxingcpp.read_barcode(image).text, "SN-0042")
            locations.append((image.size, first["size"], last["x"]))
        self.assertEqual(*locations)

    def test_invalid_code_points_to_object_and_data_row(self):
        doc = mapped("ID,Qty\n123456789012,1\n12345678,1", length=50)
        doc["items"][0].update(kind="barcode", format="ean13", module=2, height=4)
        preview = Preview()
        schedule, responses = [], []
        preview.render(entry(doc, id=1), schedule.append, lambda _event, msg: responses.append(msg))
        while schedule[0]():
            pass
        self.assertEqual(responses[0]["problemRow"], 2)
        self.assertEqual(responses[0]["problemObject"], 0)
        self.assertIn("digits", responses[0]["error"])

    def test_stale_preview_cannot_replace_current_or_hide_last_invalid_row(self):
        engine = Preview()
        callbacks, responses = [], []
        for request in (entry(mapped(), id=1), entry(mapped("ID,Qty\nA,1\n,1"), id=2)):
            engine.render(request, callbacks.append, lambda _event, data: responses.append(data))
        for callback in callbacks:
            while callback():
                pass
        self.assertEqual(len(responses), 1)
        self.assertEqual(responses[0]["id"], 2)
        self.assertEqual(responses[0]["problemRow"], 2)


class Finishing(unittest.TestCase):
    def test_final_partial_group_and_irregular_copies(self):
        by_id = finishes({"mode": "pair"}, [2, 1, 3])
        self.assertEqual([f.cut for f in by_id], ["half", "full", "full", "half", "half", "full"])
        grouped = finishes({"mode": "group", "interval": 3}, [2, 2, 1])
        self.assertEqual([f.cut for f in grouped], ["half", "half", "full", "half", "full"])
        with self.assertRaisesRegex(ValueError, "last"):
            finishes({"mode": "chain"}, [2], final=False)
        with self.assertRaisesRegex(ValueError, "laminated"):
            finishes({"mode": "pair"}, [2], media="Non-laminated")

    def test_advanced_flags_and_mirror(self):
        image, _ = compose(simple_document("Check"), 9)
        for mode, flags in (
            ("full", (192, 1, 8)),
            ("half", (128, 0, 12)),
            ("manual", (128, 0, 24)),
            ("chain", (192, 1, 0)),
        ):
            packet = raster(image, 9, finish=Finish(mode, True))
            self.assertEqual((packet[222], packet[226], packet[230]), flags)
