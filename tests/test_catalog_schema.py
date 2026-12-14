"""A caller-supplied schema must not override the site's pinned release."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
ALIASES = ("schema.json", "schema/equipment/1.0/schema.json", "vendor/schema/schema.json")


@pytest.fixture
def site(tmp_path):
    app = tmp_path / "site"
    for rel in (*ALIASES, "tools/build_catalog.py", "scripts/sync_vendor.py"):
        target = app / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, target)
    (tmp_path / "schema.json").write_text("false")
    (tmp_path / "records").mkdir()
    record = json.loads((ROOT / "catalog.json").read_bytes())[0]["record"]
    (tmp_path / "records/input.json").write_text(json.dumps(record))
    return app


def build(site):
    return subprocess.run(
        [sys.executable, str(site / "tools/build_catalog.py"), ".", "--output-dir", "out"],
        cwd=site.parent, text=True, capture_output=True,
    )


def test_caller_schema_ignored(site):
    assert build(site).returncode == 0
    result = json.loads((site.parent / "out/catalog.json").read_bytes())
    assert len(result) == 1
    assert result[0]["record_id"] == json.loads((site.parent / "records/input.json").read_bytes())["record_id"]


@pytest.mark.parametrize("path", ALIASES)
def test_drift_does_not_replace_catalog(site, path):
    output = site.parent / "out"
    output.mkdir()
    both = [output / name for name in ("catalog.json", "catalog-index.json")]
    for path_out in both:
        path_out.write_text("existing")
    (site / path).write_text("{}")
    result = build(site)
    assert result.returncode != 0 and "outputs not written" in result.stderr
    assert all(path_out.read_text() == "existing" for path_out in both)
