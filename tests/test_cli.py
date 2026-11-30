import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "table_change_report.py"


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def put(self, name, contents):
        p = self.dir / name
        p.write_text(contents, encoding="utf-8")
        return p

    def run_cli(self, a, b, *args):
        return subprocess.run([sys.executable, str(CLI), str(a), str(b), *args],
                              capture_output=True, text=True, encoding="utf-8", check=False)

    def test_demo(self):
        r = self.run_cli(ROOT / "examples/before.csv", ROOT / "examples/after.csv",
                         "--key", "run", "--key", "sample", "--tolerance", "score=0.005")
        self.assertEqual(r.returncode, 1, r.stderr)
        d = json.loads(r.stdout)
        self.assertEqual(d["summary"], dict(before_rows=3, after_rows=3, added=1,
                         removed=1, changed=1, ignored_numeric_cells=1))
        self.assertEqual(d["columns_added"], ["reviewer"])
        self.assertEqual(d["changed"][0]["key"], ["test-a", "A02"])

    def test_order_bom_and_format(self):
        a = self.put("a.csv", "\ufeffid,val\na,001\nb,2\n")
        b = self.put("b.tsv", "val\tid\n2\tb\n001\ta\n")
        r = self.run_cli(a, b, "--key", "id")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_reject_duplicate_invalid_shape_and_blank_key(self):
        a = self.put("a.csv", "id,val\na,1\n")
        cases = [
            ("id,val\na,2\na,3\n", "duplicate key"),
            ("id,val\na,2,3\n", "expected 2 fields"),
            ("id,val\n,2\n", "blank key"),
            ("id,id\na,2\n", "duplicate column"),
            ("other,val\na,2\n", "missing key"),
        ]
        for case, warning in cases:
            with self.subTest(case=case):
                b = self.put("b.csv", case)
                r = self.run_cli(a, b, "--key", "id")
                self.assertEqual(r.returncode, 2)
                self.assertIn(warning, r.stderr)

    def test_tolerance_is_opt_in_and_inclusive(self):
        a = self.put("a.csv", "id,score,label\nx,0.10,001\n")
        b = self.put("b.csv", "id,score,label\nx,0.11,1\n")
        r = self.run_cli(a, b, "--key", "id", "--tolerance", "score=0.01")
        self.assertEqual(r.returncode, 1)
        d = json.loads(r.stdout)
        self.assertEqual(d["summary"]["ignored_numeric_cells"], 1)
        self.assertEqual(d["changed"][0]["cells"][0]["column"], "label")

    def test_invalid_tolerance(self):
        a = self.put("a.csv", "id,val\nx,1\n")
        for tol in ("val=NaN", "val=-1", "id=1", "val=1e100000", "unknown=1"):
            with self.subTest(tol=tol):
                r = self.run_cli(a, a, "--key", "id", "--tolerance", tol)
                self.assertEqual(r.returncode, 2)

    def test_html_text_escaped_and_existing_file_preserved(self):
        a = self.put("a.csv", "id,val\nx,hello\n")
        b = self.put("b.csv", "id,val\nx,<script>alert(1)</script>\n")
        output = self.dir / "report.html"
        options = ("--key", "id", "--format", "html", "--output", str(output))
        r = self.run_cli(a, b, *options)
        self.assertEqual(r.returncode, 1, r.stderr)
        body = output.read_text(encoding="utf-8")
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", body)
        self.assertNotIn("<script>", body)
        r = self.run_cli(a, b, *options)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(body, output.read_text(encoding="utf-8"))

    def test_quoted_multiline_cells_and_header_only(self):
        b = self.put("b.csv", "id,val\n")
        for newline in ("\n", "\r\n"):
            with self.subTest(newline=repr(newline)):
                a = self.dir / "a.csv"
                cell = f"first, point{newline}second point"
                a.write_bytes(f'id,val{newline}x,"{cell}"{newline}'.encode("utf-8"))
                r = self.run_cli(a, b, "--key", "id")
                self.assertEqual(r.returncode, 1, r.stderr)
                self.assertEqual(json.loads(r.stdout)["removed"][0]["row"]["val"], cell)


if __name__ == "__main__":
    unittest.main()
