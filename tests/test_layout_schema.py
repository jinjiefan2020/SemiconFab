"""Integration checks for the site's default cleanroom (not the upstream validator)."""
from collections import Counter
import json
from pathlib import Path

from jsonschema import Draft202012Validator
import pytest


ROOT = Path(__file__).resolve().parents[1]


def load(path):
    return json.loads((ROOT / path).read_bytes())


SCHEMA = load("twin/layout-schema.json")
LAYOUT = load("twin/layout-default.json")


def test_layout_schema_validity():
    Draft202012Validator.check_schema(SCHEMA)
    Draft202012Validator(SCHEMA).validate(LAYOUT)
    # The site owns its bay enum, even when upstream category names change.
    categories = load("schema.json")["$defs"]["categoryEnum"]["enum"]
    bays = SCHEMA["properties"]["tools"]["items"]["properties"]["bay"]["enum"]
    assert {c for c in categories if c.startswith("osat_")} <= set(bays)


def test_default_layout_conformance():
    catalog = load("catalog.json")
    lookup = {item["record_id"]: item for item in catalog}
    assert len(lookup) == len(catalog) == 253, "Expected one entry per catalog ID"
    assert sum(c["category"].startswith("osat_") for c in catalog) == 86

    # Count physical placements, not catalog entries or distinct model IDs.
    tools = LAYOUT["tools"]
    slots = Counter(t["tool_id"] for t in tools)
    assert len(tools) == 121 and len(slots) == 103
    assert Counter(slots.values()) == {1: 89, 2: 12, 4: 2}
    assert slots.keys() <= lookup.keys()
    for tool in tools:
        entry = lookup[tool["tool_id"]]
        assert not entry["category"].startswith("osat_")
        assert tool["vendor"] == entry["vendor"]
        assert tool["rotation"] in (0, 90, 180, 270)
        assert all(type(tool[axis]) in (int, float) for axis in ("x", "z"))

    # The BOM must represent the same physical inventory. Display names and
    # physical bays are not identity keys; some differ from catalog taxonomy.
    bom = load("data/twin_bom_costs.json")
    assert len(bom) == len(slots)
    assert all(item["count"] == len(item["positions"]) for item in bom)
    assert {row["tool_id"]: row["count"] for row in bom} == slots
    assert Counter((t["tool_id"], t["bay"], t["x"], t["z"]) for t in tools) == Counter(
        (row["tool_id"], row["bay"], point["x"], point["z"])
        for row in bom for point in row["positions"]
    )


@pytest.mark.parametrize("field,value", [("rotation", 45), ("tool_id", None), ("bay", "not_a_bay")])
def test_invalid_layout_rejection(field, value):
    tool = dict(LAYOUT["tools"][0])
    if value is None:
        del tool[field]
    else:
        tool[field] = value
    bad = {"version": "1.0.0", "tools": [tool]}
    assert not Draft202012Validator(SCHEMA).is_valid(bad)
