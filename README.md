# Table Change Report

See exactly what changed between two CSV or TSV snapshots, even if software shuffled the rows. Match by stable identifiers, ignore expected rounding only in columns you specify, and generate a self-contained HTML report or JSON for a pipeline. Runs locally with no third-party Python dependencies or network requests.

## Quick start

Requires Python 3.10 or later. On Windows, use `py` if `python` is not available.

```sh
python table_change_report.py examples/before.csv examples/after.csv --key run --key sample --tolerance score=0.005 --format html --output report.html
```

Open `report.html` in a browser. The example contains one new row (A04), one removed row (A03), and one edited row (A02). The small A01 score change is ignored; the schema section shows that `reviewer` was added and `legacy_note` removed. All example records are invented.

Drop `--format html --output report.html` for JSON on standard output. To write JSON as UTF-8 on any platform, use `--output report.json`. Reports are never overwritten.

## Comparison rules

- Repeat `--key` for composite keys. Each file needs unique, nonblank key values and unique, nonblank column headers.
- Row and column order alone are not changes. Blank lines are skipped. Files must have headers and be UTF-8 (with or without a BOM). The `.tsv` suffix selects tabs; other filenames are treated as comma-separated.
- Shared non-key cells compare as exact strings by default. An opt-in tolerance is an inclusive absolute difference on a single specified column; unsupported numeric forms, including NaNs and long or extreme exponent strings, fall back to string comparison.
- Added or removed columns are reported as schema changes. Their values are not marked as changed cells for otherwise matching rows.
- Exit codes: **0** no differences, **1** differences found and report written, **2** invalid input or I/O error.
- Both tables are loaded in memory. Reports contain input cells verbatim: only share a report when you have permission to share those values.

## Development

```sh
python -m unittest discover -s tests -v
```

Bug reports are most useful with two tiny, fabricated input files, the CLI command, Python version, and expected versus actual output. Do not include private data.
