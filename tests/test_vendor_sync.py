"""Offline vendor and route checks. Negative tests touch only a temporary copy."""
import json
from pathlib import Path
import re
from shutil import copyfile, copytree
import sys
from tempfile import TemporaryDirectory
import unittest

SITE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SITE / "scripts"))
import sync_vendor as vendor  # noqa: E402


class VendorChecks(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        copytree(SITE / "vendor", self.root / "vendor")
        for name in (vendor.WHEEL, vendor.PUBLIC, vendor.TWIN, *vendor.SCHEMA_MIRRORS):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            copyfile(SITE / name, self.root / name)

    def snapshot(self):
        return {p.relative_to(self.root): p.read_bytes()
                for p in self.root.rglob("*") if p.is_file()}

    def test_verified_copies_idempotent_offline(self):
        before = self.snapshot()
        routes = vendor.sync(self.root, check=True)
        self.assertEqual([len(routes[p]) for p in "ABC"], [120, 104, 92])
        self.assertEqual(sum("recipe" in step for steps in routes.values() for step in steps), 18)
        self.assertEqual(self.snapshot(), before)
        for name in (vendor.PUBLIC, *vendor.SCHEMA_MIRRORS, "vendor/VENDOR.md"):
            (self.root / name).unlink()
        for _ in range(2):
            vendor.sync(self.root)
            self.assertEqual(self.snapshot(), before)
        vendor.sync(self.root, check=True)

    def test_reject_changed_input_before_writes(self):
        for name in ("vendor/" + vendor.CONFIG, "vendor/" + vendor.ROUTES,
                     "vendor/" + vendor.SCHEMA, "vendor/mimac2026/NOTICE", vendor.WHEEL):
            with self.subTest(name=name):
                path = self.root / name
                data = path.read_bytes()
                path.write_bytes(data + b" ")
                before = self.snapshot()
                with self.assertRaisesRegex(ValueError, "SHA256 mismatch"):
                    vendor.sync(self.root)
                self.assertEqual(before, self.snapshot())
                path.write_bytes(data)

    def test_invalid_zip_cannot_replace_checked_in_sources(self):
        bad = self.root / vendor.RELEASES["mimac2026"]["archive"]
        bad.write_bytes(b"invalid release")
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, "SHA256 mismatch"):
            vendor.sync(self.root, archives=self.root)
        self.assertEqual(before, self.snapshot())

    def test_schema_aliases(self):
        self.assertEqual(vendor.checked_schema(self.root)["$id"], vendor.SCHEMA_ID)
        for name in vendor.SCHEMA_MIRRORS:
            with self.subTest(name=name):
                path = self.root / name
                path.write_bytes(b"{}")
                with self.assertRaises(ValueError):
                    vendor.checked_schema(self.root)
                with self.assertRaises(ValueError):
                    vendor.sync(self.root, check=True)
                vendor.sync(self.root)

    def test_route_drift_fails_and_regenerates(self):
        path = self.root / vendor.PUBLIC
        original = self.snapshot()
        for product, index, field, value in [
            ("A", 119, "tool_group", "TG99_WRONG"),
            ("B", 0, "recipe", "REC_CHANGED"),
            ("C", 2, "recipe", None),  # missing is not null
        ]:
            with self.subTest(product=product, field=field):
                doc = json.loads(path.read_bytes())
                doc["products"][product]["route"][index][field] = value
                path.write_text(json.dumps(doc), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, f"{product}:{index+1}"):
                    vendor.sync(self.root, check=True)
                vendor.sync(self.root)
                self.assertEqual(self.snapshot(), original)

    def test_embedded_drift_fails_and_regenerates(self):
        path = self.root / vendor.TWIN
        original = path.read_bytes()
        for old, new in ((b"REC_WET_RCA_CLEAN", b"REC_CHANGED"),
                         (b"TG13_WET_BENCH", b"TG01_LITHO")):
            with self.subTest(value=old):
                prefix, mark, data = original.partition(vendor.START.encode())
                path.write_bytes(prefix + mark + data.replace(old, new, 1))
                with self.assertRaisesRegex(ValueError, "A:1"):
                    vendor.sync(self.root, check=True)
                vendor.sync(self.root)
                self.assertEqual(path.read_bytes(), original)

    def test_only_the_reviewed_runtime_data_and_notices_are_mirrored(self):
        engine = {"__init__", "baselines", "events", "gym_api", "metrics", "model", "sim"}
        allowed = {f"mimac2026/mimac2026/_engine/{name}.py" for name in engine}
        allowed.update({
            "mimac2026/data/routes.json", "mimac2026/mimac2026/data/fab_config.json",
            "mimac2026/LICENSE", "mimac2026/LICENSES/CC-BY-4.0.txt", "mimac2026/NOTICE",
            "mimac2026/LICENSING.md", "mimac2026/THIRD-PARTY-NOTICES.md",
            "schema/LICENSES/Apache-2.0.txt", "schema/schema.json", "simpy/LICENSE.rst",
        })
        self.assertEqual(set(vendor.PINS), allowed)
        directory = self.root / "vendor"
        self.assertEqual({p.relative_to(directory).as_posix() for p in directory.rglob("*")
                          if p.is_file()}, allowed | {"VENDOR.md"})
        wheel_dir = SITE / "benchmark" / "vendor"
        self.assertEqual({p.relative_to(SITE).as_posix() for p in wheel_dir.rglob("*")
                          if p.is_file()}, {vendor.WHEEL})
        self.assertFalse((SITE / "benchmark" / "simulator").exists())
        self.assertFalse(any(p.name in {"results", "metrics.csv", "validation.json", "sanity.txt"}
                             for p in (SITE / "benchmark").rglob("*")))

    def test_unexpected_vendor_file_is_rejected_not_deleted(self):
        extra = self.root / "vendor/mimac2026/unreviewed.txt"
        extra.write_bytes(b"unexpected")
        before = self.snapshot()
        for check in (False, True):
            with self.subTest(check=check), self.assertRaisesRegex(ValueError, "Unexpected vendored file"):
                vendor.sync(self.root, check=check)
            self.assertEqual(before, self.snapshot())

    def test_worker_fetches_pinned_engine_and_configuration(self):
        js = (SITE / "benchmark/pyodide-worker.js").read_text(encoding="utf-8")
        mappings = re.findall(r'url:\s*"([^"]+)",\s*path:\s*"([^"]+)"', js)
        expected = {
            ("../vendor/" + name, "/mimac2026/" + Path(name).name)
            for name in vendor.PINS if name.endswith(".py")
        }
        expected.add(("../vendor/" + vendor.CONFIG, "/fab_config.json"))
        self.assertEqual(len(mappings), 8)
        self.assertEqual(set(mappings), expected)
        self.assertIn('"' + vendor.WHEEL.removeprefix("benchmark/") + '"', js)
        self.assertEqual(re.findall(r"micropip\.install\(([^)]*)\)", js), ["localWheelUrl"])
        for url, _ in mappings:
            self.assertTrue((SITE / "benchmark" / url).is_file())


if __name__ == "__main__":
    unittest.main()
