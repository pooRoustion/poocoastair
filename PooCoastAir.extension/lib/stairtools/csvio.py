# -*- coding: utf-8 -*-
"""CSV export / import for the stair panel.

The panel grid is fast for a dozen types, but some designers prefer to do
a big pass in Excel. Export writes one row per (type, parameter) pair -
the long format documented in docs/csv-format.md - and import matches
rows back onto the live snapshot by (Family, Type, Parameter), never by
row number, so rows may be reordered or filtered in the spreadsheet.

All functions work on plain record dicts (see stairtools.params) and on
text, so they are fully testable outside Revit.
"""

import csv
import io

from stairtools import convert, params

FIELDS = ["Category", "Family", "Type", "Parameter", "Value",
          "Unit", "StorageType"]


def record_to_row(record):
    """Flatten one snapshot record into an export row (dict of strings)."""
    unit = u"mm" if (record.get("storage") == "Double"
                    and record.get("is_length")) else u""
    return {
        "Category": record.get("category") or u"",
        "Family": record.get("family") or u"",
        "Type": record.get("type_name") or u"",
        "Parameter": record.get("parameter") or u"",
        "Value": params.display_value(record),
        "Unit": unit,
        "StorageType": record.get("storage") or u"",
    }


def snapshot_to_rows(snapshot):
    """Export rows for a whole snapshot, sorted for stable diffs in git
    or in a spreadsheet: category, family, type, then panel parameter
    order."""
    records = list(snapshot.values())
    param_order = params.union_parameter_names(records)

    def key(record):
        name = record.get("parameter") or u""
        order = param_order.index(name) if name in param_order else 999
        return (record.get("category") or u"",
                record.get("family") or u"",
                record.get("type_name") or u"",
                order)

    return [record_to_row(r) for r in sorted(records, key=key)]


def rows_to_csv_text(rows):
    """Serialize export rows to CSV text (CRLF, UTF-8 friendly content).

    A leading BOM is added by the file-writing side (see write_csv_file)
    because Excel on Windows otherwise garbles the Chinese headers.
    """
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=FIELDS)
    writer.writeheader()
    for row in rows:
        writer.writerow(dict((f, row.get(f, u"")) for f in FIELDS))
    return buffer.getvalue()


def write_csv_file(snapshot, path):
    """Write a snapshot to ``path`` as UTF-8-with-BOM CSV. Returns path."""
    text = rows_to_csv_text(snapshot_to_rows(snapshot))
    if not isinstance(text, bytes):
        text = text.encode("utf-8")
    with io.open(path, "wb") as handle:
        handle.write(b"\xef\xbb\xbf")  # BOM so Excel reads Chinese correctly
        handle.write(text)
    return path


def parse_csv_text(text):
    """Parse imported CSV text into row dicts. Tolerates a BOM and both
    CRLF / LF line endings. Raises ValueError when required columns are
    missing."""
    if isinstance(text, bytes):
        text = text.decode("utf-8-sig")
    elif text.startswith(u"\ufeff"):
        text = text[1:]
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise ValueError("CSV has no header row")
    missing = [f for f in ("Family", "Type", "Parameter", "Value")
               if f not in reader.fieldnames]
    if missing:
        raise ValueError("CSV missing columns: {0}".format(", ".join(missing)))
    rows = []
    for raw in reader:
        row = dict((f, (raw.get(f) or u"").strip()) for f in FIELDS
                   if f in (raw or {}))
        if not row.get("Parameter"):
            continue  # skip blank lines Excel likes to append
        rows.append(row)
    return rows


def read_csv_file(path):
    with io.open(path, "rb") as handle:
        return parse_csv_text(handle.read())


def match_key(row_or_record):
    """Identity used to match an imported row to a live record."""
    if "type_name" in row_or_record:
        return (row_or_record.get("family") or u"",
                row_or_record.get("type_name") or u"",
                row_or_record.get("parameter") or u"")
    return (row_or_record.get("Family") or u"",
            row_or_record.get("Type") or u"",
            row_or_record.get("Parameter") or u"")


def apply_import(snapshot, rows):
    """Match imported rows onto a copy of ``snapshot``.

    Returns ``(edited_snapshot, applied, skipped)`` where ``applied`` is a
    list of match keys whose value changed and ``skipped`` is a list of
    ``(row, reason)`` for rows that matched nothing, hit a read-only
    parameter, or failed to parse. The edited snapshot can then go
    through the normal diff/validate/apply path, so CSV import gets the
    same single-transaction safety as grid edits.
    """
    edited = dict((k, dict(v)) for k, v in snapshot.items())
    by_match = {}
    for key, record in edited.items():
        by_match[match_key(record)] = key

    applied = []
    skipped = []
    for row in rows:
        mkey = match_key(row)
        if mkey not in by_match:
            skipped.append((row, u"项目中找不到对应的族/类型/参数"))
            continue
        record = edited[by_match[mkey]]
        if not params.is_editable(record):
            skipped.append((row, u"参数只读或不可编辑"))
            continue
        try:
            new_value = params.parse_cell(record, row.get("Value", u""))
        except ValueError as error:
            skipped.append((row, u"数值无法解析: {0}".format(error)))
            continue
        old_value = record.get("value")
        record["value"] = new_value
        if not convert.values_equal(old_value, new_value, tolerance=1e-7):
            applied.append(mkey)
    return edited, applied, skipped
