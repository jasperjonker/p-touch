"""Make the offline comparison kit. No discovery, printer I/O or private library access."""

import argparse
import csv
import hashlib
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl import Workbook

from ptouch.jobs import prepare_job
from ptouch.media import DPM
from ptouch.project import load_project, save_project
from ptouch.proof import save_proof
from ptouch.resources import example
from ptouch.tabular import read_table
from ptouch.templates import simple_document

ROOT = Path(__file__).resolve().parents[1]
BAD_ID = "Unassigned cable in the cabinet, check before installing"
IDS = [f"{i:02d}" for i in range(1, 13)]


def input_files(folder):
    # Excel numeric masks and CSV text must select the same IDs, including 01 and 07.
    rows = [[code, "2"] for code in [*IDS[:-1], BAD_ID]]
    book = Workbook()
    sheet = book.active
    sheet.title = "Cables"
    with (folder / "cables.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["ID", "Copies"])
        sheet.append(["ID", "Copies"])
        for code, copies in rows:
            writer.writerow([code, copies])
            if code.isdigit():
                sheet.append([int(code), int(copies)])
                sheet.cell(sheet.max_row, 1).number_format = "00"
            else:
                sheet.append([code, int(copies)])
    book.save(folder / "cables.xlsx")
    book.close()
    for file in ("cables.csv", "cables.xlsx"):
        snapshot = read_table(folder / file)
        if [row["cells"] for row in snapshot["rows"]] != rows:
            raise ValueError(f"Unexpected IDs or copies in {file}.")
    return rows


def project(folder, name, doc, *, proof=True):
    path = folder / (name + ".ptouch")
    save_project(path, doc)
    reopened = load_project(path)
    if proof:
        save_proof(folder / (name + ".html"), reopened)
    return reopened


def check_run(doc):
    """Verify copy order, encoding of each backing boundary and the row-seven reprint."""
    entry = {"doc": doc, "copies": 1, "width": 9}
    for high in (False, True):
        run = prepare_job([entry], 9, high, media="Laminated")
        with run.stream:
            if (
                run.count != 24
                or run.length != 24 * round(40 * DPM)
                or [f.cut for f in run.finishing] != ["half", "full"] * 12
                or [p.first for p in run.review] != list(range(0, 24, 2))
            ):
                raise ValueError("Unexpected cable length, count or boundaries.")
            pair = prepare_job([dict(entry, page=6, action="reprint")], 9, high, media="Laminated")
            with pair.stream:
                if (
                    pair.count != 2
                    or pair.finishing != run.finishing[12:14]
                    or pair.artwork(0).tobytes() != run.artwork(6).tobytes()
                ):
                    raise ValueError("Pair seven changed during reprint.")


def cable_case(folder):
    rows = input_files(folder)
    doc = example("cables")
    doc.update(name="Twelve cable pairs", page=6)
    item = doc["items"][0]
    item.update(minSize=6, value="")
    template = dict(doc, isTemplate=True, page=0)
    template["fields"] = template.pop("batch")["columns"]
    project(folder, "wrap-template", template, proof=False)
    doc["batch"].update(
        source="cables.xlsx",
        sheet="Cables",
        rows=[
            {"id": f"row-{i}", "cells": cells, "selected": True} for i, cells in enumerate(rows, 1)
        ],
    )
    invalid = project(folder, "check-row-12", doc, proof=False)
    try:
        job = prepare_job([{"doc": invalid, "copies": 1, "width": 9}], 9)
    except ValueError as error:
        if "Row 12" not in str(error) or "cannot fit" not in str(error):
            raise
    else:
        job.stream.close()
        raise ValueError("The overlong last row must stop the entire job.")
    rows[-1][0] = IDS[-1]
    fixed = project(folder, "twelve-pairs", doc)
    check_run(fixed)


def trial_files(folder):
    cable_case(folder)
    text = simple_document("M3 washers")
    text.update(name="M3 washers", tapeWidth=9, copies=1)
    project(folder, "washers", text)
    project(folder, "equipment", example("equipment"))
    project(folder, "panel", example("patch-panel"))
    project(folder, "three-pairs", example("cables"))
    shutil.copyfile(Path(__file__).with_name("trials.html"), folder / "index.html")


def build(destination):
    """Create a fresh kit. Never overwrite someone's saved measurements."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    archive = destination.with_name(destination.name + ".zip")
    checksum = archive.with_suffix(".zip.sha256")
    for path in (destination, archive, checksum):
        if path.exists():
            raise FileExistsError(f"Choose a new output name. {path} already exists.")
    with TemporaryDirectory(prefix="ptouch-trials-", dir=destination.parent) as tmp:
        folder = Path(tmp) / "trials"
        folder.mkdir()
        trial_files(folder)
        with ZipFile(archive, "x", ZIP_DEFLATED) as package:
            for file in sorted(folder.iterdir()):
                package.write(file, f"trials/{file.name}")
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        checksum.write_text(f"{digest}  {archive.name}\n", encoding="ascii")
        folder.rename(destination)
    return archive


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", type=Path, default=ROOT / "dist" / "ptouch-trials")
    args = parser.parse_args()
    print(build(args.output))
