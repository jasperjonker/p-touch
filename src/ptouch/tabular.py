"""Read local cell values, never instructions or links. Refresh is a proposed snapshot."""

import csv
import io
import re
from collections import Counter
from copy import deepcopy
from datetime import date, time
from pathlib import Path
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

MAX_BYTES = 8 * 1024 * 1024
MAX_ROWS = 2000
MAX_FIELDS = 64
MAX_CELL = 4096


def identifier():
    return uuid4().hex


def check_archive(archive, *, members=1024, total=48 * 1024 * 1024):
    files = archive.infolist()
    if len(files) > members or sum(f.file_size for f in files) > total:
        raise ValueError("The expanded file is too large. Save a smaller copy.")
    if any(f.flag_bits & 1 for f in files):
        raise ValueError("Save an unencrypted copy of this file first.")
    if len({f.filename.casefold() for f in files}) != len(files):
        raise ValueError("The file contains duplicate entries.")


def read_local(path, limit=MAX_BYTES):
    with Path(path).open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError(f"Choose a file smaller than {limit // 1024 // 1024} MB.")
    return raw


def _check_cells(values):
    if any(not isinstance(c, str) or "\0" in c or len(c) > MAX_CELL for c in values):
        raise ValueError(f"Use text cells with at most {MAX_CELL} characters.")


def validate_snapshot(data):
    columns, rows = data["columns"], data["rows"]
    if not isinstance(columns, list) or not 1 <= len(columns) <= MAX_FIELDS:
        raise ValueError(f"Use 1–{MAX_FIELDS} named columns.")
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ROWS:
        raise ValueError(f"Include a header and 1–{MAX_ROWS} data rows.")
    names = [c["name"] for c in columns]
    _check_cells(names)
    if any(not s.strip() or len(s) > 120 for s in names) or len(set(names)) != len(columns):
        raise ValueError(
            "Give every column a distinct, nonempty heading of at most 120 characters."
        )
    for group in (columns, rows):
        ids = [obj["id"] for obj in group]
        if any(not valid_id(i) for i in ids) or len(set(ids)) != len(ids):
            raise ValueError("The spreadsheet contains missing or duplicate identifiers.")
    for number, row in enumerate(rows, 1):
        if not isinstance(row["cells"], list) or len(row["cells"]) != len(columns):
            raise ValueError(f"Row {number} • The number of values does not match the headings.")
        if type(row["selected"]) is not bool:
            raise ValueError("Invalid row selection.")
        _check_cells(row["cells"])
    for attr in ("key", "copiesField"):
        if data.get(attr) and data[attr] not in {c["id"] for c in columns}:
            raise ValueError("Review the key and quantity columns before printing.")


def valid_id(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", value))


def snapshot(lines, source="Pasted cells", sheet=""):
    lines = iter(lines)
    headers = [s.strip() for s in next(lines, ())]
    if not 1 <= len(headers) <= MAX_FIELDS:
        raise ValueError(f"Use 1–{MAX_FIELDS} named columns.")
    columns = [{"id": identifier(), "name": name} for name in headers]
    rows = []
    size = 0
    for i, cells in enumerate(lines, 1):
        if i > MAX_ROWS:
            raise ValueError(f"Select at most {MAX_ROWS} data rows.")
        cells = list(cells)
        size += sum(len(c) for c in cells)
        if size > MAX_BYTES:
            raise ValueError("Select a smaller range of cells.")
        # A blank line in the middle of a strip is an intentional empty position.
        if len(cells) > len(headers):
            raise ValueError(f"Row {i} • There are more values than headings.")
        cells += [""] * (len(headers) - len(cells))
        rows.append({"id": identifier(), "cells": cells, "selected": True})
    data = {"columns": columns, "rows": rows, "source": source, "sheet": sheet}
    validate_snapshot(data)
    return data


def delimited(text, source="Pasted cells", *, delimiter=None):
    if len(text) > MAX_BYTES:
        raise ValueError("Paste a smaller range of cells.")
    text = text.removeprefix("\ufeff")
    if not delimiter:
        # Use the header alone. Later quoted values can contain newlines or other delimiters.
        first = text.partition("\n")[0]
        delimiter = max(
            ("\t", ",", ";"),
            key=lambda d: len(next(csv.reader([first], delimiter=d), [])),
        )
    try:
        return snapshot(
            csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True), source
        )
    except csv.Error as exc:
        raise ValueError(f"Check the delimiters and quotes in this table. {exc}") from exc


def _display(cell, raw):
    if raw.data_type == "f" and cell.value is None:
        raise ValueError(
            f"Cell {raw.coordinate} has no saved formula result. Paste values or recalculate and save in Excel."
        )
    if cell.data_type == "e":
        raise ValueError(f"Resolve the spreadsheet error in {cell.coordinate} first.")
    value = cell.value
    if value is None:
        return ""
    if isinstance(value, (date, time)):
        return value.isoformat()
    if type(value) is float and value.is_integer():
        value = int(value)
    if type(value) is int and re.fullmatch("0{1,64}", cell.number_format or ""):
        return str(value).zfill(len(cell.number_format))
    return str(value)


def _excel(blob, name, sheet):
    from openpyxl import load_workbook

    with ZipFile(io.BytesIO(blob)) as archive:
        check_archive(archive)
    cached = load_workbook(io.BytesIO(blob), read_only=True, data_only=True, keep_links=False)
    try:
        sheets = [s.title for s in cached.worksheets]
        if not sheets:
            raise ValueError("No worksheets found.")
        if sheet is None and len(sheets) > 1:
            return {"sheets": sheets}
        selected = sheet or sheets[0]
        if selected not in sheets:
            raise ValueError("Choose a worksheet from this file.")
        raw = load_workbook(io.BytesIO(blob), read_only=True, keep_links=False)
        try:

            def lines():
                # Ignore unreliable worksheet dimensions. Bound actual cells as we stream.
                for book in (cached, raw):
                    book[selected].reset_dimensions()
                for cells, formulas in zip(cached[selected].rows, raw[selected].rows, strict=True):
                    if len(cells) > MAX_FIELDS and any(
                        c.value is not None for c in cells[MAX_FIELDS:]
                    ):
                        raise ValueError(f"Use at most {MAX_FIELDS} columns.")
                    values = [
                        _display(c, r) for c, r in zip(cells[:MAX_FIELDS], formulas, strict=False)
                    ]
                    while values and not values[-1]:
                        values.pop()
                    yield values

            return snapshot(lines(), name, selected)
        finally:
            raw.close()
    finally:
        cached.close()


def read_table(path, sheet=None):
    path = Path(path)
    raw = read_local(path)
    if path.suffix.casefold() == ".xlsx":
        try:
            return _excel(raw, path.name, sheet)
        except ValueError:
            raise
        except (
            BadZipFile,
            KeyError,
            OSError,
            SyntaxError,
            TypeError,
            IndexError,
            RuntimeError,
        ) as exc:
            raise ValueError(
                "Cannot read this workbook. Try saving a fresh .xlsx or CSV file."
            ) from exc
    if path.suffix.casefold() not in (".csv", ".tsv", ".txt"):
        raise ValueError("Use .xlsx, UTF-8 CSV or tab-separated text.")
    try:
        text = raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("Save the table as UTF-8 CSV or Excel (.xlsx).") from exc
    return delimited(text, path.name, delimiter="\t" if path.suffix.casefold() == ".tsv" else None)


def propose_refresh(previous, incoming):
    """Reconcile by a unique key or exact row contents. Never guess between duplicates."""
    validate_snapshot(previous)
    validate_snapshot(incoming)
    candidate = deepcopy(incoming)
    old = {c["name"]: c["id"] for c in previous["columns"]}
    for col in candidate["columns"]:
        col["id"] = old.get(col["name"], col["id"])
    fields = [c["id"] for c in candidate["columns"]]
    old_fields = list(old.values())
    key = previous.get("key")
    for attr in ("key", "copiesField"):
        if previous.get(attr) in fields:
            candidate[attr] = previous[attr]

    def indexed(table, columns):
        for row in table["rows"]:
            cells = dict(zip(columns, row["cells"], strict=True))
            identity = cells.get(key) if key else tuple(sorted(cells.items()))
            yield identity, cells

    before = list(indexed(previous, old_fields))
    after = list(indexed(candidate, fields))
    originals = {k: (i, cells) for i, (k, cells) in enumerate(before)}
    old_counts = Counter(k for k, _ in before)
    new_counts = Counter(k for k, _ in after)
    matched = set()
    changes = []
    for i, (identity, cells) in enumerate(after):
        row = candidate["rows"][i]
        row["selected"] = False
        if not identity or old_counts[identity] > 1 or new_counts[identity] > 1:
            changes.append({"kind": "ambiguous", "row": i})
        elif identity in originals:
            index, old_row = originals[identity]
            prior = previous["rows"][index]
            matched.add(index)
            row.update(id=prior["id"], selected=prior["selected"])
            if old_row != cells or i != index:
                changes.append(
                    {"kind": "edited" if cells != old_row else "moved", "row": i, "old": index}
                )
        else:
            changes.append({"kind": "added", "row": i})
    for i in range(len(before)):
        if i not in matched:
            changes.append({"kind": "removed", "old": i})
    missing = [name for name, id_ in old.items() if id_ not in fields]
    return {"batch": candidate, "changes": changes, "missing": missing}
