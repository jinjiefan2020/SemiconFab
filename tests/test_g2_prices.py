"""Synthetic and pinned-snapshot smoke tests. No network, no public writes."""
import io
import json
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from price_rules import price_range
from generate_bom_data import preview
from calc_twin_capex import calculate, report
from verify_estimates import verify, PINS


def tool(tid):
    return {"tool_id": tid, "model": "M", "vendor": "V", "category": "other",
            "bay": "test", "x": 0, "z": 0}


def price(lo, hi):
    return {"basis": "category_estimate", "low_usd": lo, "high_usd": hi}


class PriceTests(unittest.TestCase):
    def test_guard_in_disposable_copy(self):
        with tempfile.TemporaryDirectory() as name:
            tmp = Path(name)
            for sub in ("scripts", "data", "twin"):
                (tmp / sub).mkdir()
            for f in ("build_price_estimates.py", "generate_bom_data.py", "price_rules.py"):
                shutil.copyfile(ROOT / "scripts" / f, tmp / "scripts" / f)
            (tmp / "catalog.json").write_text("[]")
            (tmp / "twin/layout-default.json").write_text('{"tools":[]}')
            (tmp / "data/price_estimates.json").write_text("{}")
            (tmp / "data/twin_bom_costs.json").write_text("SENTINEL")
            before = {f: f.read_bytes() for f in tmp.rglob("*") if f.is_file()}
            for script, extra, success in (
                ("build_price_estimates.py", [], False),
                ("build_price_estimates.py", ["--force"], False),
                ("generate_bom_data.py", [], True),
                ("generate_bom_data.py", ["--output","data/twin_bom_costs.json"], False),
            ):
                proc = subprocess.run([sys.executable, "-B", "scripts/" + script] + extra,
                                      cwd=tmp, capture_output=True, text=True)
                self.assertEqual(proc.returncode == 0, success)
                if script.startswith("build"):
                    self.assertIn("G2:", proc.stderr)
                self.assertEqual(before, {f:f.read_bytes() for f in tmp.rglob("*") if f.is_file()})

    def test_missing_in_read_only_cli(self):
        with tempfile.TemporaryDirectory() as name:
            tmp = Path(name)
            for sub in ("scripts", "data", "twin"):
                (tmp / sub).mkdir()
            for f in ("generate_bom_data.py", "price_rules.py"):
                shutil.copyfile(ROOT / "scripts" / f, tmp / "scripts" / f)
            (tmp / "catalog.json").write_text("[]")
            (tmp / "twin/layout-default.json").write_text(json.dumps({
                "tools": [tool("missing"), tool("zero"), tool("incomplete"), tool("malformed")]
            }))
            (tmp / "data/price_estimates.json").write_text(json.dumps({
                "zero":price(0, 0), "incomplete":price(3, None), "malformed":"invalid"
            }))
            proc = subprocess.run([sys.executable, "-B", "scripts/generate_bom_data.py"], cwd=tmp,
                                  capture_output=True, text=True, check=True)
            for name in ("missing", "incomplete", "malformed"):
                self.assertIn(name + ": price_status=missing", proc.stdout)
            self.assertNotIn("zero:", proc.stdout)
            self.assertIn("missing price: 3", proc.stdout)
            self.assertNotIn("$", proc.stdout)
            self.assertFalse((tmp / "data/twin_bom_costs.json").exists())

    def test_baseline_coverage(self):
        total, approved = verify()
        self.assertGreaterEqual(total, approved)
        self.assertEqual(approved, 167)
        tools = json.loads((ROOT / "twin/layout-default.json").read_bytes())["tools"]
        estimates = json.loads((ROOT / "data/price_estimates.json").read_bytes())
        groups, count, lo, hi = calculate(tools, estimates)
        self.assertEqual(len(tools), 121)
        self.assertEqual(count, len(tools))
        self.assertEqual(lo, sum(estimates[t["tool_id"]]["low_usd"] for t in tools))
        self.assertEqual(hi, sum(estimates[t["tool_id"]]["high_usd"] for t in tools))

    def test_change_each_protected_copy(self):
        with tempfile.TemporaryDirectory() as name:
            tmp = Path(name)
            for path in [*PINS, "catalog.json"]:
                (tmp / path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / path, tmp / path)
            for path in PINS:
                old = (tmp / path).read_bytes()
                if path == "fab-capex.html":
                    changed = old.replace(b'id="embedded-bom-data"', b'id="embedded-bom-data" ', 1)
                elif path == "data/price_estimates.json":
                    # Change a value without changing the number of approved IDs.
                    values = json.loads(old)
                    next(iter(values.values()))["high_usd"] += 1
                    changed = json.dumps(values).encode()
                else:
                    changed = old + b" "
                (tmp / path).write_bytes(changed)
                with self.assertRaisesRegex(ValueError, "snapshot changed"):
                    verify(tmp)
                (tmp / path).write_bytes(old)
            verify(tmp)

    def test_zero_is_not_unknown(self):
        self.assertEqual(price_range(price(0, 0)), (0, 0))
        self.assertEqual(price_range(price(0, 4)), (0, 4))
        for item in (price(None, 1), price(5, None), price(5, 4), price(-1, 1),
                     price(False, 1), price(float("nan"), 1), price(2, float("inf")),
                     price("0", 1), {**price(0, 0), "basis":"unknown"}, None, {}):
            self.assertIsNone(price_range(item))

    def test_missing_tool_is_not_zero_or_other_model(self):
        tools = [tool("a"), tool("a"), tool("b"), tool("c")]
        estimates = {"a":price(10, 20), "b":price(0, 0), "c":price(None, 8)}
        rows = preview(tools, estimates, {})
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["count"], 2)
        self.assertEqual(rows[1]["high_usd"], 0)
        self.assertEqual(rows[2]["price_status"], "missing")
        self.assertIsNone(rows[2]["low_usd"])
        self.assertIsNone(rows[2]["high_usd"])
        self.assertEqual(calculate(tools, estimates)[1:], (3, 20, 40))
        out = io.StringIO()
        with redirect_stdout(out):
            report(tools, estimates)
        self.assertIn("Partial subtotal", out.getvalue())
        self.assertNotIn("WFE Total", out.getvalue())

    def test_no_prices(self):
        tools = [tool("x")]
        self.assertEqual(calculate(tools, {})[1:], (0, None, None))
        out = io.StringIO()
        with redirect_stdout(out):
            report(tools, {})
        self.assertIn("unavailable", out.getvalue())
        self.assertNotIn("$0", out.getvalue())

    def test_only_explicit_zero(self):
        tools = [tool("x")]
        out = io.StringIO()
        with redirect_stdout(out):
            report(tools, {"x":price(0, 0)})
        self.assertIn("WFE Total: low $0", out.getvalue())
        self.assertIn("share unavailable", out.getvalue())


if __name__ == "__main__":
    unittest.main()
