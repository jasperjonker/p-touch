"""Check a 2,000-row workbook and decode 500 prepared QR labels without a printer."""

import time
from pathlib import Path
from tempfile import TemporaryDirectory

import zxingcpp
from openpyxl import Workbook
from PIL import Image

from ptouch.jobs import plan_part, prepare_job
from ptouch.project import load_project, save_project
from ptouch.resources import example
from ptouch.tabular import read_table


def make_batch(folder):
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["ID", "Name", "Copies"])
    for number in range(1, 2001):
        sheet.append([number, f"Pump {number:04d}", 1])
        sheet.cell(number + 1, 1).number_format = "0000"
    path = folder / "sample.xlsx"
    workbook.save(path)
    workbook.close()
    batch = read_table(path)
    columns = {c["name"]: c["id"] for c in batch["columns"]}
    batch.update(key=columns["ID"], copiesField=columns["Copies"])
    design = example("inventory")
    for item in design["items"]:
        if item.get("field"):
            item["field"] = columns[{"id": "ID", "name": "Name"}[item["field"]]]
    design["batch"] = batch
    for n, row in enumerate(batch["rows"], 1):
        assert row["cells"][0] == f"{n:04d}"
        row["selected"] = n % 4 == 0
    # A saved design must remain usable after the workbook disappears.
    project = folder / "sample.ptouch"
    save_project(project, design)
    path.unlink()
    return load_project(project)


def check_limits(entry):
    rows = entry["doc"]["batch"]["rows"]
    assert len(rows) == 2000
    rows[0]["selected"] = True
    try:
        plan_part(entry, 9)
    except ValueError as exc:
        assert "500" in str(exc), exc
    else:
        raise AssertionError("Accepted a job of 501 labels.")
    rows[0]["selected"] = False
    saved = rows[-1]["cells"][1]
    rows[-1]["cells"][1] = "Cooling pump with a name that cannot fit on this equipment label"
    try:
        job = prepare_job([entry], 9)
    except ValueError as exc:
        assert "Row 2000" in str(exc) and "cannot fit" in str(exc), exc
    else:
        job.stream.close()
        raise AssertionError("The invalid final row should have blocked the entire job.")
    rows[-1]["cells"][1] = saved
    print("Rejected a 501st label and located a fit error on row 2000.", flush=True)


def check_output(entry, high_res):
    start = time.perf_counter()
    job = prepare_job([entry], 9, high_res, media="Laminated")
    elapsed = time.perf_counter() - start
    with job.stream as stream:
        assert job.count == len(job.review) == 500
        assert stream.tell() == 0
        for i, review in enumerate(job.review, 1):
            image = job.artwork(i - 1)
            if high_res:
                image = image.resize((image.width // 2, image.height), Image.Resampling.NEAREST)
            code = zxingcpp.read_barcode(image)
            expected = f"{i * 4:04d}"
            assert code and code.text == expected and review.codes == (expected,), (i, expected)
        assert stream.tell() == 0
    dpi = 720 if high_res else 360
    print(f"360 × {dpi} dpi · prepared in {elapsed:.2f} s · all 500 QR values matched.", flush=True)


if __name__ == "__main__":
    with TemporaryDirectory(prefix="ptouch-scale-") as tmp:
        doc = make_batch(Path(tmp))
    entry = {"doc": doc, "width": 9, "copies": 1}
    check_limits(entry)
    for high in (False, True):
        check_output(entry, high)
