"""Compare two CSV or TSV snapshots by stable row keys."""
from __future__ import annotations

import argparse
import csv
import html
import json
import re
import sys
from decimal import Decimal, DecimalException, InvalidOperation, localcontext
from pathlib import Path

__version__ = "0.1.0"
NUM = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z", re.ASCII)


def load_table(path, keys):
    delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
    rows = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, delimiter=delimiter, strict=True)
        columns = next(reader, None)
        if not columns or any(not c.strip() for c in columns):
            raise ValueError(f"{path}: missing or blank column header")
        if len(set(columns)) != len(columns):
            raise ValueError(f"{path}: duplicate column headers")
        absent = [key for key in keys if key not in columns]
        if absent:
            raise ValueError(f"{path}: missing key column(s): {', '.join(absent)}")
        for values in reader:
            if not values:
                continue
            line = reader.line_num
            if len(values) != len(columns):
                raise ValueError(f"{path}:{line}: expected {len(columns)} fields, found {len(values)}")
            row = dict(zip(columns, values))
            key = tuple(row[col] for col in keys)
            if any(not v.strip() for v in key):
                raise ValueError(f"{path}:{line}: blank key component")
            if key in rows:
                raise ValueError(f"{path}:{line}: duplicate key {key!r}")
            rows[key] = row
    return columns, rows


def numeric_equal(before, after, tolerance):
    """Compare only explicitly selected numeric fields, with bounded Decimal arithmetic."""
    if before == after:
        return True
    if not all(len(v) <= 64 and NUM.fullmatch(v) for v in (before, after)):
        return False
    try:
        a, b = Decimal(before), Decimal(after)
        if not all(-500 <= v.adjusted() <= 500 and -565 <= v.as_tuple().exponent <= 500
                   for v in (a, b, tolerance)):
            return False
        with localcontext() as ctx:
            ctx.prec = 1100
            return abs(a - b) <= tolerance
    except DecimalException:
        return False


def compare(before, after, keys, tolerances):
    cols_a, a = load_table(before, keys)
    cols_b, b = load_table(after, keys)
    added_cols = [c for c in cols_b if c not in cols_a]
    removed_cols = [c for c in cols_a if c not in cols_b]
    shared = [c for c in cols_a if c in cols_b and c not in keys]
    for col in tolerances:
        if col not in shared:
            raise ValueError(f"tolerance column must be a non-key column present in both files: {col}")
    added = [{"key": key, "row": b[key]} for key in sorted(b.keys() - a.keys())]
    removed = [{"key": key, "row": a[key]} for key in sorted(a.keys() - b.keys())]
    changed, ignored = [], 0
    for key in sorted(a.keys() & b.keys()):
        cells = []
        for col in shared:
            old, new = a[key][col], b[key][col]
            if old != new:
                if col in tolerances and numeric_equal(old, new, tolerances[col]):
                    ignored += 1
                else:
                    cells.append({"column": col, "before": old, "after": new})
        if cells:
            changed.append({"key": key, "cells": cells})
    return {
        "schema_version": 1,
        "before": before.name, "after": after.name, "keys": keys,
        "tolerances": {col: str(tol) for col, tol in tolerances.items()},
        "columns_added": added_cols, "columns_removed": removed_cols,
        "summary": {"before_rows": len(a), "after_rows": len(b), "added": len(added),
                    "removed": len(removed), "changed": len(changed), "ignored_numeric_cells": ignored},
        "added": added, "removed": removed, "changed": changed,
    }


def render(report):
    def esc(value):
        return html.escape(str(value))

    def table(headers, rows):
        if not rows:
            return "<p>None.</p>"
        head = "".join(f"<th scope='col'>{esc(v)}</th>" for v in headers)
        body = "".join("<tr>" + "".join(f"<td>{esc(v)}</td>" for v in row) + "</tr>" for row in rows)
        return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"

    def key_text(key):
        return json.dumps(key, ensure_ascii=False)

    def joined(values):
        return ", ".join(values) or "None"

    changed = [(key_text(r["key"]), c["column"], c["before"], c["after"])
               for r in report["changed"] for c in r["cells"]]
    summary = table(("Metric", "Count"), [(k.replace("_", " "), v) for k, v in report["summary"].items()])
    sections = []
    for status in ("added", "removed"):
        rows = [(key_text(r["key"]), json.dumps(r["row"], ensure_ascii=False)) for r in report[status]]
        sections.append(f"<h2>{status.title()} rows</h2>" + table(("Key", "Row"), rows))
    tolerances = joined([f"{col}: {tol}" for col, tol in report["tolerances"].items()])
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Table Change Report</title>
<style>
body{{font:16px/1.55 system-ui,sans-serif;color:#1b2941;background:#f4f7fb;margin:0}}
main{{max-width:960px;margin:2rem auto;padding:0 1.25rem}} h1{{font-size:clamp(2rem,5vw,3rem);line-height:1.1}}
table{{border-collapse:collapse;width:100%;background:#fff;table-layout:fixed}}
th,td{{padding:.6rem .85rem;border:1px solid #c4cfdf;text-align:left;white-space:pre-wrap;overflow-wrap:anywhere}}
th{{background:#e0e9f7}} .eyebrow{{letter-spacing:.12em;font-size:.8rem;text-transform:uppercase}}
</style>
<main><p class="eyebrow">CSV / TSV snapshot comparison</p><h1>Table Change Report</h1>
<p><strong>Before:</strong> {esc(report["before"])}<br><strong>After:</strong> {esc(report["after"])}<br>
<strong>Key columns:</strong> {esc(joined(report["keys"]))}<br><strong>Numeric tolerances:</strong> {esc(tolerances)}</p>
<h2>Summary</h2>{summary}
<h2>Schema changes</h2><p>Columns added: {esc(joined(report["columns_added"]))}<br>
Columns removed: {esc(joined(report["columns_removed"]))}</p>
<h2>Changed cells</h2>{table(("Key", "Column", "Before", "After"), changed)}
{"".join(sections)}</main></html>"""


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("before", type=Path)
    p.add_argument("after", type=Path)
    p.add_argument("--key", action="append", required=True, help="key column; repeat for composite keys")
    p.add_argument("--tolerance", action="append", default=[], metavar="COLUMN=ABS", help="repeat for numeric columns")
    p.add_argument("--format", choices=("json", "html"), default="json")
    p.add_argument("--output", type=Path, help="create a new report instead of writing to stdout")
    args = p.parse_args(argv)
    try:
        if len(set(args.key)) != len(args.key) or any(not k.strip() for k in args.key):
            raise ValueError("keys must be distinct, nonblank column names")
        tolerances = {}
        for item in args.tolerance:
            col, sep, value = item.rpartition("=")
            if not sep or not col or col in tolerances or len(value) > 64 or not NUM.fullmatch(value):
                raise ValueError(f"invalid or repeated tolerance: {item!r}")
            tol = Decimal(value)
            if tol < 0 or not -500 <= tol.adjusted() <= 500 or not -565 <= tol.as_tuple().exponent <= 500:
                raise ValueError(f"tolerance must be nonnegative and within the supported numeric range: {item!r}")
            tolerances[col] = tol
        report = compare(args.before, args.after, args.key, tolerances)
        body = render(report) if args.format == "html" else json.dumps(report, ensure_ascii=False, indent=2)
        if args.output:
            with args.output.open("x", encoding="utf-8", newline="\n") as output:
                output.write(body + "\n")
        else:
            print(body)
    except (OSError, UnicodeError, csv.Error, ValueError, InvalidOperation) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return int(bool(report["added"] or report["removed"] or report["changed"]
                    or report["columns_added"] or report["columns_removed"]))


if __name__ == "__main__":
    raise SystemExit(main())
